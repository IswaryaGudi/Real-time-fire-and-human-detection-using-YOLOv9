import os
import smtplib
from email.message import EmailMessage
from . import db

def send_email(cfg, level, details, snapshot):
    msg = EmailMessage()
    msg["Subject"] = f"{level}: fire detected"
    msg["From"], msg["To"] = os.getenv("EMAIL_SENDER"), cfg["alert_email"]
    msg.set_content(f"Risk level: {level}\n{details}\nCheck the area now.")
    if snapshot:
        with open(os.path.join("snapshots", snapshot), "rb") as f:
            msg.add_attachment(f.read(), maintype="image", subtype="jpeg", filename=snapshot)
    with smtplib.SMTP("smtp.gmail.com", 587, timeout=20) as s:
        s.starttls()
        s.login(os.getenv("EMAIL_SENDER"), os.getenv("EMAIL_PASSWORD"))
        s.send_message(msg)

def send_sms(cfg, level, details, snapshot):
    from twilio.rest import Client
    client = Client(os.getenv("TWILIO_ACCOUNT_SID"), os.getenv("TWILIO_AUTH_TOKEN"))
    client.messages.create(body=f"{level}: fire detected. {details}",
                           from_=os.getenv("TWILIO_PHONE"), to=cfg["alert_phone"])

def send(level, details, snapshot=""):
    """One email and one SMS. A failure in one does not stop the other."""
    cfg = db.settings()
    results = []
    for name, flag, target, func in (("Email", "email_on", "alert_email", send_email),
                                     ("SMS", "sms_on", "alert_phone", send_sms)):
        if cfg[flag] != "1" or not cfg[target]:
            continue
        try:
            func(cfg, level, details, snapshot)
            results.append(f"{name} sent")
        except Exception as e:
            print(name, "error:", e)
            results.append(f"{name} failed")
    db.add_log(f"Fire {level}: {details}", ", ".join(results) or "No alert configured", snapshot)
