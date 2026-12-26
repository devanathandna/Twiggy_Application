import { createContext, useContext, useEffect, useState, type ReactNode } from 'react';
import { apiClient } from '@/lib/api';

interface User {
  id: string;
  email: string;
}

interface AuthContextValue {
  user: User | null;
  loading: boolean;
  signIn: (email: string, password: string) => Promise<{ error: string | null }>;
  signUp: (email: string, password: string) => Promise<{ error: string | null; needsOnboarding: boolean }>;
  signInWithGoogle: (credential: string) => Promise<{ error: string | null }>;
  signOut: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    // Check if user is logged in by checking token and profile
    const checkAuth = async () => {
      const token = apiClient.getToken();
      if (token) {
        try {
          const { profile } = await apiClient.getProfile();
          if (profile) {
            // Extract user info from profile or create a mock user
            setUser({ id: profile.user_id, email: 'user@example.com' });
          }
        } catch (error) {
          // Token invalid, clear it
          apiClient.setToken(null);
          setUser(null);
        }
      }
      setLoading(false);
    };
    
    checkAuth();
  }, []);

  const signIn = async (email: string, password: string) => {
    try {
      const data = await apiClient.signIn(email, password);
      setUser(data.user);
      return { error: null };
    } catch (error) {
      return { error: friendlyAuthError((error as Error).message) };
    }
  };

  const signUp = async (email: string, password: string) => {
    try {
      const data = await apiClient.signUp(email, password);
      setUser(data.user);
      // Always needs onboarding after signup
      return { error: null, needsOnboarding: true };
    } catch (error) {
      return { error: friendlyAuthError((error as Error).message), needsOnboarding: false };
    }
  };

  const signInWithGoogle = async (credential: string) => {
    try {
      const data = await apiClient.googleSignIn(credential);
      setUser(data.user);
      return { error: null };
    } catch (error) {
      return { error: friendlyAuthError((error as Error).message) };
    }
  };

  const signOut = async () => {
    await apiClient.signOut();
    setUser(null);
  };

  return (
    <AuthContext.Provider value={{ user, loading, signIn, signUp, signInWithGoogle, signOut }}>
      {children}
    </AuthContext.Provider>
  );
}

function friendlyAuthError(msg: string): string {
  if (msg.includes('already registered') || msg.includes('already exists') || msg.includes('EMAIL_EXISTS')) {
    return 'This email is already signed up. Try logging in instead.';
  }
  if (msg.includes('Invalid login') || msg.includes('invalid credentials') || msg.includes('INVALID_CREDENTIALS')) {
    return 'Incorrect email or password.';
  }
  if (msg.includes('Password should be') || msg.includes('at least 6')) {
    return 'Password must be at least 6 characters.';
  }
  if (msg.includes('rate limit') || msg.includes('Too many')) {
    return 'Too many attempts. Please wait a moment and try again.';
  }
  return msg;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used within AuthProvider');
  return ctx;
}
