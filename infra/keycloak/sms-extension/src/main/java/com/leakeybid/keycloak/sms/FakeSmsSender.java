package com.leakeybid.keycloak.sms;

import java.util.concurrent.atomic.AtomicLong;

final class FakeSmsSender implements SmsSender {
    private static final AtomicLong IDS = new AtomicLong();

    @Override
    public void send(String mobileE164, String message) {
        // Deliberately do not log or return the OTP. Tests should use a private sink.
        IDS.incrementAndGet();
    }
}
