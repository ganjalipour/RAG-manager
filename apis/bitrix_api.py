from typing import Any, Dict, List

import requests
from utils import get_conf

BITRIX_BASE_URL = get_conf(
    "BITRIX_BASE_URL", "https://bagcilardis.bitrix24.com.tr/rest/530/iwzo6ph0ljwlh3b2"
)
LEAD_ENDPOINT = f"{BITRIX_BASE_URL}/crm.lead.list.json"
CONTACT_ENDPOINT = f"{BITRIX_BASE_URL}/crm.contact.get.json"
LANGUAGE_FALLBACK = "English"


country_code_to_lang = {
    "+90": "Turkish",  # Turkey
    "+1": "English",  # USA
    "+44": "English",  # UK
    "+33": "French",  # France
    "+49": "German",  # Germany
    "+32": "Dutch",  # Belgium
    "+34": "Spanish",  # Spain
    "+7": "Russian",  # Russia
    "+91": "Hindi",  # India
    "+351": "Portuguese",  # Portugal
    "+55": "Portuguese",  # Brazil
    "+972": "Hebrew",  # Israel
    "+46": "Swedish",  # Sweden
    "+47": "Danish",  # Norway
    "+45": "Danish",  # Denmark
    "+81": "Japanese",  # Japan
    "+86": "Chinese",  # China
    "+82": "Korean",  # South Korea
    "+375": "Belarusian",  # Belarus
    "+387": "Bosnian",  # Bosnia and Herzegovina
    "+359": "Bulgarian",  # Bulgaria
    "+385": "Croatian",  # Croatia
    "+420": "Czech",  # Czech Republic
    "+372": "Estonian",  # Estonia
    "+358": "Finnish",  # Finland
    "+995": "Georgian",  # Georgia
    "+30": "Greek",  # Greece
    "+852": "Cantonese",  # Hong Kong
    "+36": "Hungarian",  # Hungary
    "+354": "Icelandic",  # Iceland
    "+62": "Indonesian",  # Indonesia
    "+39": "Italian",  # Italy
    "+370": "Lithuanian",  # Lithuania
    "+371": "Latvian",  # Latvia
    "+389": "Macedonian",  # North Macedonia
    "+60": "Malay",  # Malaysia
    "+31": "Dutch",  # Netherlands
    "+64": "Maori",  # New Zealand
    "+977": "Nepali",  # Nepal
    "+48": "Polish",  # Poland
    "+40": "Romanian",  # Romania
    "+381": "Serbian",  # Serbia
    "+421": "Slovak",  # Slovakia
    "+386": "Slovenian",  # Slovenia
    "+27": "Afrikaans",  # South Africa
    "+63": "Tagalog",  # Philippines
    "+66": "Thai",  # Thailand
    "+380": "Ukrainian",  # Ukraine
    "+84": "Vietnamese",  # Vietnam
    "+98": "Persian",  # Iran
    "+92": "Urdu",  # Pakistan
    "+94": "Tamil",  # Sri Lanka
    "+966": "Arabic",  # Saudi Arabia
    "+213": "Arabic",  # Algeria
    "+973": "Arabic",  # Bahrain
    "+269": "Arabic",  # Comoros
    "+253": "Arabic",  # Djibouti
    "+20": "Arabic",  # Egypt
    "+964": "Arabic",  # Iraq
    "+962": "Arabic",  # Jordan
    "+965": "Arabic",  # Kuwait
    "+961": "Arabic",  # Lebanon
    "+218": "Arabic",  # Libya
    "+222": "Arabic",  # Mauritania
    "+212": "Arabic",  # Morocco
    "+968": "Arabic",  # Oman
    "+970": "Arabic",  # Palestine
    "+974": "Arabic",  # Qatar
    "+252": "Arabic",  # Somalia
    "+249": "Arabic",  # Sudan
    "+963": "Arabic",  # Syria
    "+216": "Arabic",  # Tunisia
    "+971": "Arabic",  # United Arab Emirates
    "+967": "Arabic",  # Yemen
    "+374": "Armenian",  # Armenia
    "+994": "Azerbaijani",  # Azerbaijan
    "+34-3": "Catalan",  # Spain (Catalonia)
    "+91-2": "Gujarati",  # India (Gujarat)
    "+91-3": "Kannada",  # India (Karnataka)
    "+7-3": "Kazakh",  # Kazakhstan
    "+91-4": "Marathi",  # India (Maharashtra)
    "+255": "Swahili",  # Tanzania
    "+44-2": "Welsh",  # UK (Wales)
    "+34-2": "Galician",  # Spain (Galicia)
}


def get_language_from_phone(phone: str) -> str:
    """Given a phone number, return likely language based on country code."""
    phone = (
        phone.strip()
        .replace(" ", "")
        .replace("(", "")
        .replace(")", "")
        .replace("-", "")
    )
    for code in sorted(country_code_to_lang, key=len, reverse=True):
        if phone.startswith(code):
            return country_code_to_lang[code]
    return LANGUAGE_FALLBACK


def get_all_new_leads() -> List[Dict[str, Any]]:
    """Fetch all new leads (STATUS_ID=NEW) from Bitrix24.
    Handles pagination automatically.
    """
    leads = []
    start = 0
    while True:
        payload = {
            "filter": {"STATUS_ID": "NEW"},
            "select": ["ID", "NAME", "LAST_NAME", "PHONE", "CONTACT_ID"],
            "start": start,
        }
        try:
            response = requests.post(LEAD_ENDPOINT, json=payload)
            response.raise_for_status()
            data = response.json()

        except requests.RequestException as e:
            print(f"Failed to get leads: {e}")
            break

        result = data.get("result", [])
        if not result:
            break
        leads.extend(result)

        if "next" in data:
            start = data["next"]
        else:
            break
    return leads


def get_contact_phones(contact_id: Any) -> List[str]:
    """Given a Bitrix24 contact id, fetch the contact's phone numbers."""
    payload = {"id": contact_id}
    try:
        response = requests.post(CONTACT_ENDPOINT, json=payload)
        response.raise_for_status()
        data = response.json()
        return [
            ph.get("VALUE")
            for ph in data.get("result", {}).get("PHONE", [])
            if ph.get("VALUE")
        ]
    except requests.RequestException as e:
        print(f"Could not retrieve phones for contact {contact_id}: {e}")
        return []


def get_lead_phone_numbers() -> List[Dict[str, Any]]:
    """Retrieve phone numbers for all new leads.
    If a lead does not have a phone number, try retrieving it from its linked contact.
    """
    leads = get_all_new_leads()
    phone_numbers = []
    for lead in leads:
        lead_id = lead.get("ID")
        lead_name = lead.get("NAME", "")
        lead_last_name = lead.get("LAST_NAME", "")

        # Combine first and last name
        full_name = f"{lead_name} {lead_last_name}".strip()
        if not full_name:
            full_name = f"Lead {lead_id}"

        phones = lead.get("PHONE")
        if phones:
            for ph in phones:
                value = ph.get("VALUE")
                if value:
                    lang = get_language_from_phone(value)
                    phone_numbers.append(
                        {
                            "lead_id": lead_id,
                            "name": full_name,
                            "phone": value,
                            "language": lang,
                        }
                    )
        else:
            contact_id = lead.get("CONTACT_ID")
            if contact_id and str(contact_id).isdigit() and int(contact_id) > 0:
                for value in get_contact_phones(contact_id):
                    lang = get_language_from_phone(value)
                    phone_numbers.append(
                        {
                            "lead_id": lead_id,
                            "name": full_name,
                            "phone": value,
                            "language": lang,
                        }
                    )
    return phone_numbers


if __name__ == "__main__":
    phone_data = get_lead_phone_numbers()
    print(f"phone_data = {phone_data}")
    for entry in phone_data:
        print(
            f"Lead ID: {entry['lead_id']}, Phone: {entry['phone']}, Language: {entry['language']}"
        )
