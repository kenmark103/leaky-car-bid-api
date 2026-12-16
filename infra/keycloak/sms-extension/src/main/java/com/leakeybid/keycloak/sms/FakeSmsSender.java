package com.leakeybid.keycloak.sms;

import java.util.concurrent.atomic.AtomicLong;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;

final class FakeSmsSender implements SmsSender {
    private static final AtomicLong IDS = new AtomicLong();

    @Override
    public void send(String mobileE164, String message) throws Exception {
        // The sink is test-only and is never logged or returned through an API.
        String sink = System.getenv().getOrDefault("KEYCLOAK_SMS_TEST_SINK", "/tmp/leakeybid-sms-test-sink.jsonl");
        Files.writeString(Path.of(sink), mobileE164 + "\t" + message + System.lineSeparator(),
                StandardOpenOption.CREATE, StandardOpenOption.WRITE, StandardOpenOption.APPEND);
        IDS.incrementAndGet();
    }
}
