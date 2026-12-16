FROM maven:3.9.9-eclipse-temurin-17 AS build
WORKDIR /build
COPY sms-extension/pom.xml sms-extension/pom.xml
COPY sms-extension/src sms-extension/src
RUN mvn -q -f sms-extension/pom.xml package

FROM quay.io/keycloak/keycloak:26.0.7
COPY --from=build /build/sms-extension/target/leakeybid-keycloak-sms-0.1.0.jar /opt/keycloak/providers/
COPY themes/leakeybid /opt/keycloak/themes/leakeybid
