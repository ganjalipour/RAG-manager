"""Project's utils"""

import io
import os
from os import path
from pathlib import Path
from typing import Any

from dotenv import dotenv_values, load_dotenv

from logger import LOG

PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
CACHE_EMBED_DIR = os.path.join(PROJECT_DIR, "storage", "cache")
LOGS_DIR = os.path.join(PROJECT_DIR, "storage", "")


def get_project_dir() -> str:
    """Get project directory for binary file, so it can modify the file from the project directory.
       instead from binary temp directory. Like: logs file, csv file.

    Returns:
        Project Directory by using project environment execution path
    """
    return PROJECT_DIR


def load_config() -> dict:
    """Loads the environment variables from the '.env' file.

    Returns:
        A dictionary containing the loaded environment variables.
    """
    # Load environment variables from the .env file
    env_file_path = os.environ.get("SECRET_NAME") or path.join(get_project_dir(), ".env")
    temp_dir = path.join(get_project_dir(), ".env")
    project_env = os.environ.get("PROJECT_ENV")
    LOG.debug(f"{project_env}")
    try:
        if project_env == "prod":
            with open(temp_dir, "w") as temp_file:
                temp_file.write(io.StringIO(env_file_path).getvalue())

            env_vars = dotenv_values(dotenv_path=temp_dir)

            for key, value in env_vars.items():
                os.environ[key] = str(value)

            if path.exists(temp_dir):
                os.remove(temp_dir)
            dict_env = dict(os.environ)
            return dict_env

        elif path.exists(env_file_path):
            load_dotenv(env_file_path)

        dict_env = dict(os.environ)
        return dict_env

    except (
        FileNotFoundError,
        PermissionError,
        IsADirectoryError,
        UnicodeDecodeError,
    ) as e:
        LOG.exception(f"Error loading .env file: {e}")
    except Exception as e:
        LOG.exception(f"Unexpected error loading .env file: {e}")

    return {}


def get_model_path(key="bert") -> str:
    """Gets the path of the model for a given task and model name."""
    config = load_config()
    return path.join(get_project_dir(), config[f"{key}-info"]["path"])


config = load_config()

def get_conf(key: str, default_value=None) -> Any:
    """Gets the value for a given key in the configuration file."""
    try:
        return config[key]
    except KeyError:
        LOG.exception(f"`{key}` env variable not found")
        return default_value


def create_path_if_not_exist(path):
    """
    Creates the specified path recursively if it doesn't already exist.

    Args:
        path (str): The path to create.
    """

    try:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        print(f"Error creating path '{path}': {e}")
