import { beforeEach, describe, expect, it } from "vitest";
import { useAuthStore } from "@/stores/authStore";

describe("authStore", () => {
  beforeEach(() => {
    useAuthStore.getState().clearSession();
  });

  it("stores session and preserves refresh token when rotating access only", () => {
    useAuthStore.getState().setSession({
      access: "acc-1",
      refresh: "ref-1",
      user: {
        id: 1,
        username: "admin",
        email: "admin@marketpulse.local",
        first_name: "",
        last_name: "",
        role: "ADMIN",
        telegram_username: "",
        telegram_linked: false,
    two_factor_enabled: false,
      },
    });

    useAuthStore.getState().setAccessToken("acc-2");
    expect(useAuthStore.getState().accessToken).toBe("acc-2");
    expect(useAuthStore.getState().refreshToken).toBe("ref-1");

    useAuthStore.getState().clearSession();
    expect(useAuthStore.getState().accessToken).toBeNull();
    expect(useAuthStore.getState().user).toBeNull();
  });
});