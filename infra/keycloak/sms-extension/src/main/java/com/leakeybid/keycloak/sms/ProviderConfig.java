package com.leakeybid.keycloak.sms;

import java.net.URI;

final class ProviderConfig {
    final boolean enabled;
    final String provider;
    final URI baseUrl;
    final String environment;
    final String runtimeEnvironment;
    final String username;
    final String apiKey;
    final String senderId;
    final int ttlSeconds;
    final int resendCooldownSeconds;
    final int maxAttempts;

    private ProviderConfig() {
        enabled = Boolean.parseBoolean(env("KEYCLOAK_BIDDER_PHONE_ENABLED", "false"));
        provider = env("SMS_PROVIDER", "fake").toLowerCase();
        baseUrl = URI.create(env("AFRICASTALKING_BASE_URL", "https://api.sandbox.africastalking.com/version1/messaging"));
        environment = env("AFRICASTALKING_ENV", "sandbox");
        runtimeEnvironment = env("ENV", "dev").toLowerCase();
        username = env("AFRICASTALKING_USERNAME", "");
        apiKey = env("AFRICASTALKING_API_KEY", "");
        senderId = env("AFRICASTALKING_SENDER_ID", "");
        ttlSeconds = integer("KEYCLOAK_BIDDER_OTP_TTL_SECONDS", 300);
        resendCooldownSeconds = integer("KEYCLOAK_BIDDER_OTP_RESEND_COOLDOWN_SECONDS", 60);
        maxAttempts = integer("KEYCLOAK_BIDDER_OTP_MAX_ATTEMPTS", 5);
        if (enabled && "prod".equals(runtimeEnvironment) && "fake".equals(provider)) {
            throw new IllegalStateException("The fake SMS provider is not allowed in production");
        }
        if (enabled && !"fake".equals(provider) && !"africastalking".equals(provider)) {
            throw new IllegalStateException("Unsupported SMS_PROVIDER: " + provider);
        }
        if (enabled && "africastalking".equals(provider) && (username.isBlank() || apiKey.isBlank() || senderId.isBlank())) {
            throw new IllegalStateException("Africa's Talking credentials are required when the phone flow is enabled");
        }
    }

    static ProviderConfig load() { return new ProviderConfig(); }

    private static String env(String name, String fallback) {
        String value = System.getenv(name);
        return value == null ? fallback : value.trim();
    }

    private static int integer(String name, int fallback) {
        String value = System.getenv(name);
        return value == null || value.isBlank() ? fallback : Integer.parseInt(value);
    }
}
