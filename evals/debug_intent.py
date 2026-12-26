#!/usr/bin/env python3
"""Debug one Genie intent end-to-end with timestamped logs.

Uses /api/chat/stream so tool_call_start/tool_call_done/done events are printed
as they arrive, then fetches cart/orders afterwards.
"""
from __future__ import annotations

import argparse
import json
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterator, Optional, Tuple

import httpx

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INTENTS = ROOT / "Dataset" / "twiggy_genie_v1" / "intents.json"
RESULTS_DIR = ROOT / "evals" / "results"


def ts() -> str:
    return datetime.now().strftime("%H:%M:%S.%f")[:-3]


def safe(value: Any, limit: int = 500) -> str:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=True)
    text = text.encode("ascii", "replace").decode()
    return text[:limit]


def log(msg: str) -> None:
    print(f"[{ts()}] {msg}", flush=True)


def iter_sse(response: httpx.Response) -> Iterator[Tuple[str, str]]:
    event: Optional[str] = None
    data_lines: list[str] = []
    for line in response.iter_lines():
        if line == "":
            if event or data_lines:
                yield event or "message", "\n".join(data_lines)
            event, data_lines = None, []
        elif line.startswith("event:"):
            event = line[len("event:"):].strip()
        elif line.startswith("data:"):
            data_lines.append(line[len("data:"):].lstrip())
    if event or data_lines:
        yield event or "message", "\n".join(data_lines)


def load_intent(intent_id: int, intents_path: Path) -> Dict[str, Any]:
    intents = json.loads(intents_path.read_text(encoding="utf-8"))
    for intent in intents:
        if int(intent.get("id")) == intent_id:
            return intent
    raise SystemExit(f"intent id {intent_id} not found")


def timed_post(client: httpx.Client, path: str, **kwargs: Any) -> Tuple[httpx.Response, float]:
    start = time.perf_counter()
    resp = client.post(path, **kwargs)
    return resp, (time.perf_counter() - start) * 1000


def timed_get(client: httpx.Client, path: str, **kwargs: Any) -> Tuple[httpx.Response, float]:
    start = time.perf_counter()
    resp = client.get(path, **kwargs)
    return resp, (time.perf_counter() - start) * 1000


def main() -> None:
    parser = argparse.ArgumentParser(description="Debug one Genie intent with timestamped logs")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--intents", default=str(DEFAULT_INTENTS))
    parser.add_argument("--intent-id", type=int, default=2)
    parser.add_argument("--text", default=None, help="override the intent text")
    args = parser.parse_args()

    intent = load_intent(args.intent_id, Path(args.intents))
    text = args.text or intent["text"]
    profile = intent.get("profile") or {}
    budget = int(profile.get("budget") or 1000)

    log(f"intent {intent['id']}: {text}")
    log(f"profile={safe(profile)}")

    with httpx.Client(base_url=args.base_url, timeout=180.0) as client:
        token_payload = {
            "diet": profile.get("diet", "veg"),
            "allergens": profile.get("allergens") or [],
            "city": profile.get("city", "Bengaluru"),
            "budget": budget,
        }
        log(f"POST /api/eval/token payload={safe(token_payload)}")
        token_resp, token_ms = timed_post(client, "/api/eval/token", json=token_payload)
        log(f"/api/eval/token -> {token_resp.status_code} in {token_ms:.0f} ms")
        token_resp.raise_for_status()
        token = token_resp.json()["token"]
        headers = {"Authorization": f"Bearer {token}"}

        chat_payload = {"message": text, "history": []}
        log(f"POST /api/chat/stream payload={safe(chat_payload)}")
        chat_start = time.perf_counter()
        last_event_at = chat_start
        final_result: Optional[Dict[str, Any]] = None

        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        RESULTS_DIR.mkdir(parents=True, exist_ok=True)
        llm_log_path = RESULTS_DIR / f"debug_llm_{stamp}.jsonl"
        log_f = open(llm_log_path, "a", encoding="utf-8")

        def record(event: str, data: str) -> None:
            try:
                payload = json.loads(data)
            except Exception:
                payload = data
            log_f.write(json.dumps({"ts": ts(), "event": event, "data": payload}, ensure_ascii=True) + "\n")
            log_f.flush()

        log(f"full event log -> {llm_log_path}")

        with client.stream(
            "POST",
            "/api/chat/stream",
            headers={**headers, "Content-Type": "application/json"},
            json=chat_payload,
        ) as stream:
            log(f"stream status={stream.status_code} content-type={stream.headers.get('content-type')}")
            stream.raise_for_status()
            for event, data in iter_sse(stream):
                now = time.perf_counter()
                gap = (now - last_event_at) * 1000
                total = (now - chat_start) * 1000
                last_event_at = now
                record(event, data)
                if event == "tool_call_start":
                    try:
                        payload = json.loads(data)
                        log(f"+{gap:8.0f}ms total={total:8.0f}ms TOOL_START {payload.get('tool')} params={safe(payload.get('params'), 300)}")
                    except Exception:
                        log(f"+{gap:8.0f}ms total={total:8.0f}ms TOOL_START raw={safe(data, 300)}")
                elif event == "tool_call_done":
                    try:
                        payload = json.loads(data)
                        log(
                            f"+{gap:8.0f}ms total={total:8.0f}ms TOOL_DONE {payload.get('tool')} "
                            f"is_error={payload.get('is_error')} result={safe(payload.get('result'), 300)}"
                        )
                    except Exception:
                        log(f"+{gap:8.0f}ms total={total:8.0f}ms TOOL_DONE raw={safe(data, 300)}")
                elif event == "tool_call_data":
                    try:
                        payload = json.loads(data)
                        log(f"+{gap:8.0f}ms total={total:8.0f}ms TOOL_DATA {payload.get('tool')} output={safe(payload.get('output'), 4000)}")
                    except Exception:
                        log(f"+{gap:8.0f}ms total={total:8.0f}ms TOOL_DATA raw={safe(data, 4000)}")
                elif event == "llm_request":
                    try:
                        payload = json.loads(data)
                        msgs = payload.get("messages") or []
                        tools = payload.get("tools") or []
                        log(
                            f"+{gap:8.0f}ms total={total:8.0f}ms LLM_REQUEST round={payload.get('round')} "
                            f"model={payload.get('model')} tool_choice={payload.get('tool_choice')} "
                            f"messages={len(msgs)} tools={len(tools)}"
                        )
                        log(f"     LLM_REQUEST_FULL {safe(payload, 40000)}")
                    except Exception:
                        log(f"+{gap:8.0f}ms total={total:8.0f}ms LLM_REQUEST raw={safe(data, 40000)}")
                elif event == "llm_response":
                    try:
                        payload = json.loads(data)
                        log(
                            f"+{gap:8.0f}ms total={total:8.0f}ms LLM_RESPONSE round={payload.get('round')} "
                            f"finish={payload.get('finish_reason')} content={safe(payload.get('content'), 1000)}"
                        )
                        if payload.get("tool_calls"):
                            log(f"     LLM_TOOL_CALLS {safe(payload.get('tool_calls'), 4000)}")
                    except Exception:
                        log(f"+{gap:8.0f}ms total={total:8.0f}ms LLM_RESPONSE raw={safe(data, 4000)}")
                elif event == "llm_error":
                    try:
                        payload = json.loads(data)
                        log(
                            f"+{gap:8.0f}ms total={total:8.0f}ms LLM_ERROR round={payload.get('round')} "
                            f"status={payload.get('status')} body={safe(payload.get('body'), 1000)}"
                        )
                    except Exception:
                        log(f"+{gap:8.0f}ms total={total:8.0f}ms LLM_ERROR raw={safe(data, 2000)}")
                elif event == "done":
                    try:
                        final_result = json.loads(data)
                    except Exception:
                        final_result = None
                    log(f"+{gap:8.0f}ms total={total:8.0f}ms DONE reply={safe((final_result or {}).get('reply'), 300)}")
                    if final_result:
                        log(
                            "DONE details "
                            f"pending_confirmation_id={final_result.get('pending_confirmation_id')} "
                            f"high_value_pending={final_result.get('high_value_pending')} "
                            f"cart_total={(final_result.get('cart') or {}).get('total')} "
                            f"order={(final_result.get('order') or {}).get('id') if final_result.get('order') else None} "
                            f"tool_calls={len(final_result.get('tool_calls') or [])}"
                        )
                elif event == "error":
                    log(f"+{gap:8.0f}ms total={total:8.0f}ms ERROR {safe(data, 400)}")
                else:
                    log(f"+{gap:8.0f}ms total={total:8.0f}ms {event.upper()} {safe(data, 200)}")

        log_f.close()
        chat_total_ms = (time.perf_counter() - chat_start) * 1000
        log(f"/api/chat/stream finished in {chat_total_ms:.0f} ms (full events in {llm_log_path})")

        cart_resp, cart_ms = timed_get(client, "/api/cart", headers=headers)
        log(f"GET /api/cart -> {cart_resp.status_code} in {cart_ms:.0f} ms")
        if cart_resp.status_code == 200:
            cart = cart_resp.json().get("cart") or {}
            log(f"cart items={len(cart.get('items') or [])} total={cart.get('total')} restaurant_id={cart.get('restaurant_id')}")

        orders_resp, orders_ms = timed_get(client, "/api/orders", headers=headers)
        log(f"GET /api/orders -> {orders_resp.status_code} in {orders_ms:.0f} ms")
        if orders_resp.status_code == 200:
            orders = orders_resp.json().get("orders") or []
            log(f"orders={len(orders)} statuses={[o.get('status') for o in orders]}")

        log(f"TOTAL elapsed={(time.perf_counter() - chat_start + token_ms / 1000):.1f}s (chat={chat_total_ms / 1000:.1f}s)")


if __name__ == "__main__":
    main()
