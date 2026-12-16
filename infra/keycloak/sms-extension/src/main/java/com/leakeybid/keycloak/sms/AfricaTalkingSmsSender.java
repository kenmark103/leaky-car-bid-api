package com.leakeybid.keycloak.sms;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.net.URLEncoder;

final class AfricaTalkingSmsSender implements SmsSender {
    private final ProviderConfig config;
    private final HttpClient client = HttpClient.newHttpClient();

    AfricaTalkingSmsSender(ProviderConfig config) { this.config = config; }

    @Override
    public void send(String mobileE164, String message) throws Exception {
        String body = "username=" + encode(config.username)
                + "&to=" + encode(mobileE164)
                + "&message=" + encode(message)
                + "&from=" + encode(config.senderId);
        HttpRequest request = HttpRequest.newBuilder(URI.create(config.baseUrl.toString()))
                .header("Accept", "application/json")
                .header("Content-Type", "application/x-www-form-urlencoded")
                .header("apiKey", config.apiKey)
                .POST(HttpRequest.BodyPublishers.ofString(body))
                .build();
        HttpResponse<String> response = client.send(request, HttpResponse.BodyHandlers.ofString());
        if (response.statusCode() < 200 || response.statusCode() >= 300) {
            throw new IllegalStateException("Africa's Talking rejected the SMS request");
        }
    }

    private static String encode(String value) {
        return URLEncoder.encode(value, StandardCharsets.UTF_8);
    }
}
