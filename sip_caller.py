"""
SIP Caller Script
This script is used to create a SIP participant without affecting the main application event loop.
It should be executed as a separate process with the necessary parameters.
"""

import asyncio
import json
import sys
from logger import LOG

async def create_sip_participant(params):
    """Create a SIP participant with the given parameters."""
    try:
        from livekit import api
        from livekit.protocol.sip import CreateSIPParticipantRequest
    except ImportError as e:
        LOG.exception(json.dumps({"success": False, "error": f"Import error: {e}"}))
        return

    try:
        # Set up LiveKit API client
        livekit_api = api.LiveKitAPI(
            url=params["livekit_url"],
            api_key=params["livekit_api_key"],
            api_secret=params["livekit_api_secret"]
        )

        # Create SIP participant request
        request = CreateSIPParticipantRequest(
            sip_trunk_id=params["sip_trunk_id"],
            sip_call_to=params["sip_call_to"],
            room_name=params["room_name"],
            participant_identity=params["participant_identity"]
        )

        # Set optional parameters if provided
        if "participant_name" in params and params["participant_name"]:
            request.participant_name = params["participant_name"]

        if "dtmf" in params and params["dtmf"]:
            request.dtmf = params["dtmf"]

        # Convert play_dialtone to proper Python boolean
        if "play_dialtone" in params:
            request.play_dialtone = bool(params["play_dialtone"])
        else:
            request.play_dialtone = True

        # Make the API call
        participant = await livekit_api.sip.create_sip_participant(request)

        # Extract participant ID and return result
        participant_id = getattr(participant, "participant_id", "unknown")
        LOG.info(json.dumps({"success": True, "participant_id": participant_id}))

    except Exception as e:
        LOG.exception(json.dumps({"success": False, "error": str(e)}))
    finally:
        if 'livekit_api' in locals():
            await livekit_api.aclose()


def main():
    """Parse command line arguments and create SIP participant."""
    if len(sys.argv) != 2:
        LOG.info(json.dumps({"success": False, "error": "Usage: sip_caller.py <json_params>"}))
        return

    try:
        # Parse the JSON parameters
        params = json.loads(sys.argv[1])
        asyncio.run(create_sip_participant(params))
    except json.JSONDecodeError as e:
        LOG.error(json.dumps({"success": False, "error": f"Invalid JSON parameters: {e}"}))
    except Exception as e:
        LOG.exception(json.dumps({"success": False, "error": f"Unexpected error: {e}"}))


if __name__ == "__main__":
    main()