package com.leakeybid.keycloak.sms;

import jakarta.ws.rs.core.MultivaluedMap;
import org.keycloak.authentication.AuthenticationFlowContext;
import org.keycloak.authentication.AuthenticationFlowError;
import org.keycloak.authentication.Authenticator;
import org.keycloak.models.KeycloakSession;
import org.keycloak.models.KeycloakSessionFactory;
import org.keycloak.models.RealmModel;
import org.keycloak.models.UserModel;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.time.Instant;
import java.util.HexFormat;

public final class LeakeyBidOtpAuthenticator implements Authenticator {
    private static final String CODE_HASH = "leakeybid.otp.hash";
    private static final String EXPIRES_AT = "leakeybid.otp.expires";
    private static final String SENT_AT = "leakeybid.otp.sent";
    private static final String ATTEMPTS = "leakeybid.otp.attempts";
    private static final String PHONE = "mobile_e164";
    private final KeycloakSession session;
    private final ProviderConfig config;
    private final SecureRandom random = new SecureRandom();

    public LeakeyBidOtpAuthenticator(KeycloakSession session) {
        this.session = session;
        this.config = ProviderConfig.load();
    }

    @Override
    public void authenticate(AuthenticationFlowContext context) {
        if (!config.enabled) {
            context.failure(AuthenticationFlowError.INTERNAL_ERROR);
            return;
        }
        UserModel user = context.getUser();
        if (user == null) {
            challenge(context, null, true);
        } else {
            issueCode(context, user.getFirstAttribute(PHONE), false);
        }
    }

    @Override
    public void action(AuthenticationFlowContext context) {
        MultivaluedMap<String, String> form = context.getHttpRequest().getDecodedFormParameters();
        if (context.getUser() == null) {
            String mobile = form.getFirst(PHONE);
            if (!isE164(mobile)) {
                challenge(context, "Enter a valid phone number in international format, for example +254700000000.", true);
                return;
            }
            UserModel user = context.getSession().users().searchForUserByUserAttributeStream(context.getRealm(), PHONE, mobile).findFirst().orElse(null);
            if (user == null) {
                challenge(context, "We could not verify that phone number.", true);
                return;
            }
            context.setUser(user);
            issueCode(context, mobile, false);
            return;
        }
        String mobile = context.getUser().getFirstAttribute(PHONE);
        if ("resend".equals(form.getFirst("action"))) {
            issueCode(context, mobile, true);
            return;
        }
        String expected = context.getAuthenticationSession().getAuthNote(CODE_HASH);
        String expires = context.getAuthenticationSession().getAuthNote(EXPIRES_AT);
        int attempts = integer(context.getAuthenticationSession().getAuthNote(ATTEMPTS));
        String supplied = form.getFirst("code");
        if (expected == null || expires == null || Instant.now().getEpochSecond() >= Long.parseLong(expires)) {
            challenge(context, "The code has expired. Request a new code.", false);
            return;
        }
        if (attempts >= config.maxAttempts) {
            challenge(context, "Too many attempts. Request a new code.", false);
            return;
        }
        context.getAuthenticationSession().setAuthNote(ATTEMPTS, Integer.toString(attempts + 1));
        if (supplied == null || !MessageDigest.isEqual(expected.getBytes(StandardCharsets.UTF_8), digest(supplied).getBytes(StandardCharsets.UTF_8))) {
            challenge(context, "The code is incorrect.", false);
            return;
        }
        context.getAuthenticationSession().removeAuthNote(CODE_HASH);
        context.getAuthenticationSession().removeAuthNote(EXPIRES_AT);
        context.getAuthenticationSession().removeAuthNote(ATTEMPTS);
        context.getUser().setSingleAttribute("phone_number_verified", "true");
        context.success();
    }

    private void issueCode(AuthenticationFlowContext context, String mobile, boolean resend) {
        long now = Instant.now().getEpochSecond();
        String previous = context.getAuthenticationSession().getAuthNote(SENT_AT);
        if (resend && previous != null && now - Long.parseLong(previous) < config.resendCooldownSeconds) {
            challenge(context, "Please wait before requesting another code.", false);
            return;
        }
        String code = String.format("%06d", random.nextInt(1_000_000));
        try {
            sender().send(mobile, "Your LeakeyBid verification code is " + code + ". It expires in " + config.ttlSeconds + " seconds.");
        } catch (Exception ex) {
            context.failure(AuthenticationFlowError.INTERNAL_ERROR);
            return;
        }
        var auth = context.getAuthenticationSession();
        auth.setAuthNote(CODE_HASH, digest(code));
        auth.setAuthNote(EXPIRES_AT, Long.toString(now + config.ttlSeconds));
        auth.setAuthNote(SENT_AT, Long.toString(now));
        auth.setAuthNote(ATTEMPTS, "0");
        challenge(context, null, false);
    }

    private SmsSender sender() {
        return "africastalking".equals(config.provider) ? new AfricaTalkingSmsSender(config) : new FakeSmsSender();
    }

    private void challenge(AuthenticationFlowContext context, String error, boolean phoneRequired) {
        var form = context.form();
        if (error != null) form.setError(error);
        form.setAttribute("phoneRequired", phoneRequired);
        context.challenge(form.createForm("phone-otp.ftl"));
    }

    private static boolean isE164(String value) {
        return value != null && value.matches("\\+[1-9]\\d{7,14}");
    }

    private static String digest(String code) {
        try {
            return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(code.getBytes(StandardCharsets.UTF_8)));
        } catch (java.security.NoSuchAlgorithmException impossible) {
            throw new IllegalStateException("SHA-256 is unavailable", impossible);
        }
    }

    private static int integer(String value) { return value == null ? 0 : Integer.parseInt(value); }

    @Override public boolean requiresUser() { return false; }
    @Override public boolean configuredFor(KeycloakSession session, RealmModel realm, UserModel user) { return user.getFirstAttribute(PHONE) != null; }
    @Override public void setRequiredActions(KeycloakSession session, RealmModel realm, UserModel user) { }
    @Override public void close() { }
}
