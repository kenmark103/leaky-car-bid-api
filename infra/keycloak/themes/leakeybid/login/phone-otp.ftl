<#import "template.ftl" as layout>
<@layout.registrationLayout displayMessage=true; section>
  <#if section = "header">Verify your phone
  <#elseif section = "form">
    <form id="kc-phone-otp-form" action="${url.loginAction}" method="post">
      <#if phoneRequired?? && phoneRequired>
        <div class="form-group"><label for="mobile_e164">Phone number</label><input id="mobile_e164" name="mobile_e164" type="tel" inputmode="tel" autocomplete="tel" required /></div>
        <input type="submit" value="Send code" />
      <#else>
        <div class="form-group"><label for="code">Verification code</label><input id="code" name="code" type="text" inputmode="numeric" autocomplete="one-time-code" required /></div>
        <input type="submit" value="Verify" />
        <button type="submit" name="action" value="resend">Resend code</button>
      </#if>
    </form>
  </#if>
</@layout.registrationLayout>
