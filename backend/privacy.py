"""Privacy-related environment settings; called before importing Qt or optional AI libs."""
import os

def set_privacy_env():
    for key,value in {'DO_NOT_TRACK':'1','SCARF_NO_ANALYTICS':'true','HF_HUB_DISABLE_TELEMETRY':'1','HF_HUB_OFFLINE':'1','TRANSFORMERS_OFFLINE':'1','HF_DATASETS_OFFLINE':'1','ANONYMIZED_TELEMETRY':'False'}.items():os.environ[key]=value
