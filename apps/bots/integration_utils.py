import requests

from logger import LOG


def extract_user_and_business_data(data):
    """
    Extracts the phone number, profile name, business number ID, and full message dict from WhatsApp data.
    """
    recipient_phone_number = "Unknown"
    profile_name = "Unknown"
    business_number_id = "Unknown"
    message = {}

    try:
        entry = data.get("entry", [])[0]
        change = entry.get("changes", [])[0]
        value = change.get("value", {})

        business_number_id = value.get("metadata", {}).get("phone_number_id", "Unknown")

        contact = value.get("contacts", [])[0]
        profile_name = contact.get("profile", {}).get("name", "Unknown")
        recipient_phone_number = contact.get("wa_id", "Unknown")

        # Ensure recipient_phone_number is a string
        if not isinstance(recipient_phone_number, str):
            recipient_phone_number = "Unknown"

        # Extract full message object (not just text body)
        messages = value.get("messages", [])
        if messages:
            message = messages[0]  # return full message object here
        else:
            LOG.warning("No valid message found in the webhook payload")

    except Exception as e:
        LOG.error(f"Error extracting user and business data: {e}")

    return recipient_phone_number, profile_name, business_number_id, message


def send(
    recipient_phone_number, profile_name, access_token, business_number_id, message
):
    """Handles sending messages through the WhatsApp API."""
    if not all([access_token, business_number_id, recipient_phone_number]):
        LOG.error("Missing necessary credentials for sending WhatsApp message.")
        return

    url = f"https://graph.facebook.com/v23.0/{business_number_id}/messages/"
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
    }
    data = {
        "messaging_product": "whatsapp",
        "to": recipient_phone_number,
        "type": "text",
        "text": {"body": message},
    }

    response = requests.post(url, headers=headers, json=data)

    if response.status_code == 200:
        LOG.info(f"Message sent successfully: {response.json()}")
    else:
        LOG.error(
            f"Failed to send message. Status: {response.status_code}, Response: {response.text}"
        )


def send_typing_indicator(phone_number_id, access_token, message_id):
    url = f"https://graph.facebook.com/v23.0/{phone_number_id}/messages"
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
    }
    payload = {
        "messaging_product": "whatsapp",
        "status": "read",
        "message_id": message_id,
        "typing_indicator": {"type": "text"},
    }

    try:
        response = requests.post(url, headers=headers, json=payload)
        response.raise_for_status()
        LOG.info("Typing indicator sent successfully.")
    except Exception as e:
        LOG.warning(f"Failed to send typing indicator: {str(e)}")


def send_instagram_message(
    user_psid, reply_text, access_token, instagram_business_account_id
):
    url = f"https://graph.instagram.com/v23.0/{instagram_business_account_id}/messages"
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
    }
    payload = {
        "messaging_product": "instagram",
        "recipient": {"id": user_psid},
        "message": {"text": reply_text},
    }

    try:
        response = requests.post(url, headers=headers, json=payload)
        response.raise_for_status()
        LOG.info(f"Instagram reply sent: {reply_text} to user {user_psid}")
    except Exception as e:
        LOG.error(
            f"Failed to send Instagram message: {str(e)} | Response: {response.text}"
        )
