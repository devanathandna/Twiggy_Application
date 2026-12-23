import { useState } from 'react';
import { ArrowRight, Check, Loader2 } from 'lucide-react';
import type { Profile } from '@/lib/types';

const CITIES = ['Bangalore', 'Chennai', 'Delhi', 'Hyderabad', 'Mumbai', 'Pune'];
const ALLERGENS = ['Peanuts', 'Dairy', 'Gluten', 'Shellfish', 'Soy', 'Tree nuts'];
const DIETS = [
  { value: 'vegetarian', label: 'Vegetarian' },
  { value: 'jain', label: 'Jain' },
  { value: 'eggetarian', label: 'Eggetarian' },
  { value: 'non-vegetarian', label: 'Non-vegetarian' },
];

interface Props {
  onComplete: (profile: Profile) => Promise<void>;
}

export default function OnboardingFlow({ onComplete }: Props) {
  const [step, setStep] = useState(0);
  const [diet, setDiet] = useState<string | null>(null);
  const [city, setCity] = useState<string | null>(null);
  const [allergens, setAllergens] = useState<string[]>([]);
  const [customAllergen, setCustomAllergen] = useState('');
  const [budget, setBudget] = useState<number | null>(null);
  const [budgetInput, setBudgetInput] = useState('');
  const [address, setAddress] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const total = 5;
  const progress = ((step + 1) / total) * 100;

  const allergenToggles = [...ALLERGENS, ...customAllergen.split(',').map((s) => s.trim()).filter(Boolean)];

  const canNext = [diet !== null, city !== null, true, budget !== null, address.trim().length > 4][step];

  const buildProfile = (): Profile => ({
    diet: diet ?? 'vegetarian',
    city: city ?? 'Bangalore',
    allergens: allergens.map((a) => a.toLowerCase()).filter((a) => a !== 'none'),
    budget,
    address: address.trim(),
  });

  const handleFinish = async () => {
    setBusy(true);
    setError(null);
    try {
      await onComplete(buildProfile());
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Something went wrong. Please try again.');
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen bg-stone-50 flex items-center justify-center p-4">
      <div className="w-full max-w-xl">
        <div className="mb-8">
          <div className="flex justify-between items-baseline mb-2">
            <span className="text-sm font-medium text-stone-500">Question {step + 1} of {total}</span>
            <span className="text-sm text-stone-400">{Math.round(progress)}%</span>
          </div>
          <div className="h-2 bg-stone-200 rounded-full overflow-hidden">
            <div className="h-full bg-orange-500 rounded-full transition-all duration-500" style={{ width: `${progress}%` }} />
          </div>
        </div>

        <div className="bg-white rounded-2xl shadow-xl shadow-stone-200/60 border border-stone-100 p-8">
          {step === 0 && (
            <>
              <h2 className="text-2xl font-bold text-stone-900 mb-6">What's your preferred diet?</h2>
              <div className="grid grid-cols-2 gap-3">
                {DIETS.map((d) => (
                  <button
                    key={d.value} type="button" onClick={() => setDiet(d.value)}
                    className={`py-4 rounded-xl border-2 font-semibold transition-all ${
                      diet === d.value
                        ? 'border-orange-500 bg-orange-50 text-orange-700'
                        : 'border-stone-200 text-stone-700 hover:border-stone-300 hover:bg-stone-50'
                    }`}
                  >
                    {d.label}
                  </button>
                ))}
              </div>
            </>
          )}

          {step === 1 && (
            <>
              <h2 className="text-2xl font-bold text-stone-900 mb-6">Where do you usually order from?</h2>
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
                {CITIES.map((c) => (
                  <button
                    key={c} type="button" onClick={() => setCity(c)}
                    className={`py-4 rounded-xl border-2 font-semibold transition-all ${
                      city === c
                        ? 'border-orange-500 bg-orange-50 text-orange-700'
                        : 'border-stone-200 text-stone-700 hover:border-stone-300 hover:bg-stone-50'
                    }`}
                  >
                    {c}
                  </button>
                ))}
              </div>
            </>
          )}

          {step === 2 && (
            <>
              <h2 className="text-2xl font-bold text-stone-900 mb-2">Any food allergies or preferences?</h2>
              <p className="text-stone-500 text-sm mb-6">Select all that apply. We'll flag dishes that contain these.</p>
              <div className="flex flex-wrap gap-2 mb-4">
                {['None', ...allergenToggles].map((a) => {
                  const selected = a === 'None' ? allergens.length === 0 : allergens.includes(a);
                  return (
                    <button
                      key={a} type="button"
                      onClick={() => {
                        if (a === 'None') { setAllergens([]); return; }
                        setAllergens((prev) => prev.includes(a) ? prev.filter((x) => x !== a) : [...prev, a]);
                      }}
                      className={`px-4 py-2.5 rounded-full border-2 text-sm font-medium transition-all ${
                        selected
                          ? a === 'None' ? 'border-green-500 bg-green-50 text-green-700' : 'border-orange-500 bg-orange-50 text-orange-700'
                          : 'border-stone-200 text-stone-600 hover:border-stone-300'
                      }`}
                    >
                      {selected && a !== 'None' && <Check className="inline w-3.5 h-3.5 mr-1 -mt-0.5" />}
                      {a}
                    </button>
                  );
                })}
              </div>
              <input
                type="text" value={customAllergen} onChange={(e) => setCustomAllergen(e.target.value)}
                placeholder="Other allergies (comma separated)"
                className="w-full px-4 py-3 rounded-lg border border-stone-300 focus:outline-none focus:ring-2 focus:ring-orange-400 focus:border-transparent"
              />
            </>
          )}

          {step === 3 && (
            <>
              <h2 className="text-2xl font-bold text-stone-900 mb-6">What's your typical order budget?</h2>
              <div className="flex flex-wrap gap-3 mb-5">
                {[200, 500, 1000, 2000].map((b) => (
                  <button
                    key={b} type="button"
                    onClick={() => { setBudget(b); setBudgetInput(String(b)); }}
                    className={`px-6 py-3 rounded-xl border-2 font-semibold transition-all ${
                      budget === b
                        ? 'border-orange-500 bg-orange-50 text-orange-700'
                        : 'border-stone-200 text-stone-700 hover:border-stone-300'
                    }`}
                  >
                    ₹{b}{b === 2000 ? '+' : ''}
                  </button>
                ))}
              </div>
              <label htmlFor="budget" className="block text-sm font-medium text-stone-700 mb-1.5">Or enter a custom amount</label>
              <div className="relative">
                <span className="absolute left-4 top-1/2 -translate-y-1/2 text-stone-500">₹</span>
                <input
                  id="budget" type="number" min={50} max={10000} value={budgetInput}
                  onChange={(e) => {
                    setBudgetInput(e.target.value);
                    const n = Number(e.target.value);
                    setBudget(e.target.value && n >= 50 ? n : null);
                  }}
                  placeholder="500"
                  className="w-full pl-9 pr-4 py-3 rounded-lg border border-stone-300 focus:outline-none focus:ring-2 focus:ring-orange-400 focus:border-transparent"
                />
              </div>
            </>
          )}

          {step === 4 && (
            <>
              <h2 className="text-2xl font-bold text-stone-900 mb-6">What's your delivery address?</h2>
              <textarea
                value={address} onChange={(e) => setAddress(e.target.value)} rows={3}
                placeholder="Flat / house no, street, area, landmark"
                className="w-full px-4 py-3 rounded-lg border border-stone-300 focus:outline-none focus:ring-2 focus:ring-orange-400 focus:border-transparent resize-none"
              />
            </>
          )}

          {error && (
            <div role="alert" className="mt-4 text-sm text-red-700 bg-red-50 border border-red-200 rounded-lg px-4 py-3">{error}</div>
          )}

          <button
            type="button" disabled={!canNext || busy}
            onClick={() => (step === total - 1 ? handleFinish() : setStep((s) => s + 1))}
            className="mt-8 w-full flex items-center justify-center gap-2 bg-orange-500 hover:bg-orange-600 disabled:opacity-40 disabled:cursor-not-allowed text-white font-semibold py-3.5 rounded-xl transition-colors"
          >
            {busy && <Loader2 className="w-4 h-4 animate-spin" />}
            {step === total - 1 ? "Let's order!" : 'Next'}
            {step < total - 1 && <ArrowRight className="w-4 h-4" />}
          </button>
        </div>
      </div>
    </div>
  );
}

export function OnboardingSummary({ profile, onContinue }: { profile: Profile; onContinue: () => void }) {
  const lines: string[] = [];
  lines.push(profile.diet === 'non-vegetarian' ? 'Non-veg' : profile.diet.charAt(0).toUpperCase() + profile.diet.slice(1));
  lines.push(profile.city);
  if (profile.allergens.length) lines.push(`No ${profile.allergens.join(', ')}`);
  if (profile.budget) lines.push(`₹${profile.budget} budget`);
  return (
    <div className="min-h-screen bg-stone-50 flex items-center justify-center p-4">
      <div className="w-full max-w-lg bg-white rounded-2xl shadow-xl shadow-stone-200/60 border border-stone-100 p-8 text-center">
        <div className="inline-flex items-center justify-center w-14 h-14 rounded-full bg-green-100 mb-4">
          <Check className="w-7 h-7 text-green-600" />
        </div>
        <h2 className="text-2xl font-bold text-stone-900 mb-3">You're all set!</h2>
        <p className="text-stone-600 mb-2">We'll remember your preferences:</p>
        <p className="text-stone-900 font-medium mb-8">{lines.join(' · ')}</p>
        {profile.address && <p className="text-sm text-stone-400 mb-8">Delivering to: {profile.address}</p>}
        <button
          type="button" onClick={onContinue}
          className="w-full bg-orange-500 hover:bg-orange-600 text-white font-semibold py-3.5 rounded-xl transition-colors"
        >
          Let's order!
        </button>
      </div>
    </div>
  );
}
