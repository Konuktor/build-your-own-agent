import configparser

config = configparser.ConfigParser()
config.read("settings.ini")
RETRIES = config.getint("net", "retries")


def retry_count():
    return RETRIES
