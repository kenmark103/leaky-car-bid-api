package com.leakeybid.keycloak.sms;

import org.keycloak.Config;
import org.keycloak.authentication.Authenticator;
import org.keycloak.authentication.AuthenticatorFactory;
import org.keycloak.models.AuthenticationExecutionModel;
import org.keycloak.models.KeycloakSession;
import org.keycloak.models.KeycloakSessionFactory;
import org.keycloak.provider.ProviderConfigProperty;

import java.util.List;

public final class LeakeyBidOtpAuthenticatorFactory implements AuthenticatorFactory {
    public static final String ID = "leakeybid-phone-otp";
    private static final LeakeyBidOtpAuthenticatorFactory INSTANCE = new LeakeyBidOtpAuthenticatorFactory();
    public static LeakeyBidOtpAuthenticatorFactory getInstance() { return INSTANCE; }
    @Override public String getId() { return ID; }
    @Override public String getReferenceCategory() { return "leakeybid-phone"; }
    @Override public boolean isConfigurable() { return false; }
    @Override public boolean isUserSetupAllowed() { return false; }
    @Override public AuthenticationExecutionModel.Requirement[] getRequirementChoices() { return new AuthenticationExecutionModel.Requirement[] { AuthenticationExecutionModel.Requirement.REQUIRED, AuthenticationExecutionModel.Requirement.DISABLED }; }
    @Override public String getDisplayType() { return "LeakeyBid phone OTP"; }
    @Override public String getHelpText() { return "Verifies the user's phone using the configured SMS provider."; }
    @Override public List<ProviderConfigProperty> getConfigProperties() { return List.of(); }
    @Override public Authenticator create(KeycloakSession session) { return new LeakeyBidOtpAuthenticator(session); }
    @Override public void init(Config.Scope config) { }
    @Override public void postInit(KeycloakSessionFactory factory) { }
    @Override public void close() { }
}
