"""External service: SMS via the Africa's Talking sandbox.
If credentials are not set, the message is only logged, so the app still runs offline."""  # module description
import os  # lets us read environment variables


def send_sms(message):  # send a text message to the owner; returns True if it was sent
    user = os.environ.get("AT_USERNAME")  # Africa's Talking account name ("sandbox" for testing)
    key = os.environ.get("AT_API_KEY")  # secret API key
    phone = os.environ.get("ALERT_PHONE")  # phone number that receives alerts
    if not (user and key and phone):  # any of the three settings is missing
        print(f"[SMS not configured] {message}")  # show the message in the console instead
        return False  # report that no SMS was sent
    try:  # network calls can fail, so guard them
        import requests  # library for making web requests (imported here so tests without it still load)
        base = "https://api.sandbox.africastalking.com" if user == "sandbox" \
            else "https://api.africastalking.com"  # choose the sandbox or live server
        r = requests.post(  # send the SMS request to the provider
            f"{base}/version1/messaging",  # the messaging endpoint
            headers={"apiKey": key, "Accept": "application/json"},  # authenticate and ask for a JSON reply
            data={"username": user, "to": phone, "message": message},  # who it is from, who gets it, and the text
            timeout=10)  # give up after 10 seconds
        return r.status_code in (200, 201)  # True if the provider accepted the request
    except Exception as e:  # never let an SMS failure break a sale
        print(f"[SMS failed] {e}")  # log what went wrong
        return False  # report that the SMS was not sent
