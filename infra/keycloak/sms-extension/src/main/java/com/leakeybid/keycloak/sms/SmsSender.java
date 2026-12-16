package com.leakeybid.keycloak.sms;

public interface SmsSender {
    void send(String mobileE164, String message) throws Exception;
}
