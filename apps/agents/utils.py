# apps/bots/utils.py

import json
import logging
import os
import sys
from subprocess import run

from django.conf import settings

from logger import LOG
from .models import Call

logger = logging.getLogger("bots")


def create_sip_participant(data):
    """
    Create a SIP participant by executing the sip_caller.py script.

    Args:
        data: Dictionary containing the SIP call parameters

    Returns:
        Dict containing the result of the operation
    """
    try:
        # Create the parameters dictionary
        params = {
            "livekit_url": settings.LIVEKIT_URL,
            "livekit_api_key": settings.LIVEKIT_API_KEY,
            "livekit_api_secret": settings.LIVEKIT_API_SECRET,
            "sip_trunk_id": data["sip_trunk_id"],
            "sip_call_to": data["sip_call_to"],
            "room_name": data["room_name"],
            "participant_identity": data["participant_identity"],
            "play_dialtone": data.get("play_dialtone", True),
        }

        # Add optional parameters if they exist
        if "participant_name" in data:
            params["participant_name"] = data["participant_name"]

        if "dtmf" in data:
            params["dtmf"] = data["dtmf"]

        # Convert the parameters to JSON
        json_params = json.dumps(params)

        # Get the path to the Python interpreter
        python_executable = sys.executable

        # Get the path to the sip_caller.py script
        script_path = os.path.join(settings.BASE_DIR, "sip_caller.py")

        # Make sure the script is executable
        if not os.path.exists(script_path):
            logger.error(f"SIP caller script not found at {script_path}")
            return {"success": False, "error": "SIP caller script not found"}

        logger.info(f"Running SIP caller script: {python_executable} {script_path}")

        # Execute the script with the parameters
        result = run(
            [python_executable, script_path, json_params],
            capture_output=True,
            text=True,
        )

        # Log the result for debugging
        logger.info(f"SIP script stdout: {result.stdout}")
        if result.stderr:
            logger.error(f"SIP script stderr: {result.stderr}")
        
        # Check if the script ran successfully
        if result.returncode != 0:
            error_msg = f"SIP script failed with return code {result.returncode}: {result.stderr}"
            logger.error(error_msg)
            return {"success": False, "error": error_msg}
        
        # Try to parse the JSON output
        try:
            output = json.loads(result.stdout.strip()) if result.stdout.strip() else {"success": True}
            return output
        except json.JSONDecodeError:
            logger.warning(f"Could not parse SIP script output as JSON: {result.stdout}")
            return {"success": True, "output": result.stdout}

    except Exception as e:
        logger.exception("Error executing SIP script")
        return {"success": False, "error": str(e)}


def update_call_status(
    bot_id, call_id, status, transcript=None, call_end_time=None, duration=None
) -> bool:
    """Update call status, end time, transcript, and recording URL based on webhook data.

    Args:
        bot_id: Bot identifier
        call_id: Call identifier
        status: New call status
        call_end_time: Call end timestamp (optional)
        transcript: Call transcript (optional)
        duration: Call duration in seconds (optional)
    """
    try:
        call = Call.objects.get(id=call_id, bot_id=bot_id)

        if not call:
            LOG.error(f"call ID is not exist")
            return False

        current_status = call.status.strip().upper() if call.status else ""
        if current_status in ['COMPLETED', 'NOT ANSWERED']:
            return False

        call.status = status
        call.call_end_time = call_end_time or call.call_end_time
        call.transcript = transcript or call.transcript
        call.duration = duration or call.duration
        call.save()
        return True
    except Call.DoesNotExist:
        LOG.error(f"No call found for bot_id {bot_id}")
        return False
    except Exception as e:
        LOG.exception(f"Failed to update call status for bot_id {bot_id}: {str(e)}")
        return False
