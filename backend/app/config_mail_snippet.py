# À fusionner dans Settings (app/config.py) :

    # Mail - prioriser BREVO_API_KEY sur Vercel
    BREVO_API_KEY: str = ""
    MAIL_FROM: str = "Exprex <exprexshopp1@gmail.com>"
    MAIL_DEBUG: bool = False
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_TLS: bool = True
    SMTP_SSL: bool = False
    OTP_TTL_SECONDS: int = 600
    OTP_RESEND_COOLDOWN_SECONDS: int = 60
    OTP_MAX_ATTEMPTS: int = 5
    OTP_PEPPER: str = ""
    REQUIRE_EMAIL_VERIFIED: bool = True
