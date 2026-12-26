import { useEffect, useState } from 'react';
import { AuthProvider, useAuth } from '@/context/AuthContext';
import { apiClient } from '@/lib/api';
import { loadProfile, saveProfile } from '@/lib/genie';
import type { Profile } from '@/lib/types';
import AuthScreen from '@/screens/AuthScreen';
import OnboardingFlow, { OnboardingSummary } from '@/screens/OnboardingFlow';
import ChatScreen from '@/screens/ChatScreen';
import GroupOrderScreen from '@/screens/GroupOrderScreen';

function AppInner() {
  const { user, loading, signOut } = useAuth();
  const isGroupLink = window.location.pathname.startsWith('/group/');
  const [profile, setProfile] = useState<Profile | null>(null);
  const [profileLoaded, setProfileLoaded] = useState(false);
  const [showSummary, setShowSummary] = useState(false);
  const [backendUp, setBackendUp] = useState<boolean | null>(null);

  // Wake the backend (Render free tier sleeps when idle) + keep a status signal
  useEffect(() => {
    let alive = true;
    const ping = async () => {
      try {
        await apiClient.health();
        if (alive) setBackendUp(true);
      } catch {
        if (alive) setBackendUp(false);
      }
    };
    ping();
    const id = setInterval(ping, 60000);
    return () => { alive = false; clearInterval(id); };
  }, []);

  useEffect(() => {
    if (!user) { setProfile(null); setProfileLoaded(false); setShowSummary(false); return; }
    loadProfile().then((p) => {
      setProfile(p);
      setProfileLoaded(true);
      if (!p?.address) setShowSummary(false);
    });
  }, [user]);

  if (isGroupLink) return <GroupOrderScreen />;

  if (loading || (user && !profileLoaded)) {
    return (
      <div className="min-h-screen bg-stone-50 flex items-center justify-center">
        <div className="w-8 h-8 border-4 border-orange-200 border-t-orange-500 rounded-full animate-spin" />
      </div>
    );
  }

  if (!user) return <AuthScreen />;

  const needsOnboarding = !profile?.address;

  if (needsOnboarding && !showSummary) {
    return (
      <OnboardingFlow
        onComplete={async (p) => {
          await saveProfile(p, true);
          setProfile(p);
          setShowSummary(true);
        }}
      />
    );
  }

  if (showSummary && profile) {
    return <OnboardingSummary profile={profile} onContinue={() => setShowSummary(false)} />;
  }

  return <ChatScreen profile={profile} onProfileUpdated={setProfile} backendUp={backendUp} />;
}

export default function App() {
  return (
    <AuthProvider>
      <AppInner />
    </AuthProvider>
  );
}
