import configparser

config = configparser.ConfigParser()
config.read("settings.ini")
RETRY_LIMIT = config.getint("net", "retry_limit")


def retry_limit() -> int:
    return RETRY_LIMIT
