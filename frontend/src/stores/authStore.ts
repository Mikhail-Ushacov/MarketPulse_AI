import { create } from "zustand";
import { persist } from "zustand/middleware";
import type { components } from "@/api/schema";

export type UserProfile = components["schemas"]["UserProfile"];

interface AuthState {
  accessToken: string | null;
  refreshToken: string | null;
  user: UserProfile | null;
  setSession: (payload: { access: string; refresh: string; user: UserProfile }) => void;
  setAccessToken: (access: string, refresh?: string) => void;
  setUser: (user: UserProfile) => void;
  clearSession: () => void;
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set) => ({
      accessToken: null,
      refreshToken: null,
      user: null,
      setSession: ({ access, refresh, user }) =>
        set({ accessToken: access, refreshToken: refresh, user }),
      setAccessToken: (access, refresh) =>
        set((prev) => ({
          accessToken: access,
          refreshToken: refresh ?? prev.refreshToken,
        })),
      setUser: (user) => set({ user }),
      clearSession: () => set({ accessToken: null, refreshToken: null, user: null }),
    }),
    {
      name: "marketpulse-auth-v1",
      partialize: (state) => ({
        accessToken: state.accessToken,
        refreshToken: state.refreshToken,
        user: state.user,
      }),
    },
  ),
);