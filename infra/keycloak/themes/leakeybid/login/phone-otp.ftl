<#import "template.ftl" as layout>
<@layout.registrationLayout displayMessage=true; section>
  <#if section = "header">Verify your phone
  <#elseif section = "form">
    <form id="kc-phone-otp-form" action="${url.loginAction}" method="post">
      <div class="form-group"><label for="code">Verification code</label><input id="code" name="code" type="text" inputmode="numeric" autocomplete="one-time-code" required /></div>
      <input type="submit" value="Verify" />
      <button type="submit" name="action" value="resend">Resend code</button>
    </form>
  </#if>
</@layout.registrationLayout>
