"""Application configuration via Pydantic Settings."""

from pydantic_settings import BaseSettings
from pydantic import field_validator
from typing import List


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    # Database
    DATABASE_URL: str = "sqlite+aiosqlite:///./data/auditor.db"

    # Server
    HOST: str = "0.0.0.0"
    PORT: int = 8000

    # WebSocket
    WS_HEARTBEAT_INTERVAL: int = 30

    # Ping / Scan limits
    PING_WORKER_LIMIT: int = 80
    PING_TIMEOUT: float = 2.0
    NMAP_TIMEOUT: int = 300
    IPERF_DEFAULT_DURATION: int = 10
    MAX_TARGETS_PER_PHASE: int = 65535

    # Data directory
    DATA_DIR: str = "./data"

    # Logging
    LOG_LEVEL: str = "INFO"

    # CORS
    CORS_ORIGINS: List[str] = ["http://localhost:5173", "http://localhost:3000"]

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, v):
        if isinstance(v, str):
            return [origin.strip() for origin in v.split(",")]
        return v

    # Industrial ports to scan
    INDUSTRIAL_PORTS: dict = {
        "21": "FTP",
        "22": "SSH",
        "23": "Telnet-Legacy",
        "25": "SMTP",
        "80": "HTTP",
        "102": "S7-Siemens",
        "161": "SNMP",
        "443": "HTTPS",
        "502": "Modbus-TCP",
        "503": "Modbus-TCP-Alt",
        "504": "Modbus-TCP-Alt2",
        "1089": "FF-Annunciation",
        "1090": "FF-FMS",
        "1091": "FF-SM",
        "2222": "EtherNetIP-UDP",
        "4000": "Profibus-DP",
        "4001": "Profibus-PA",
        "4002": "Industrial-Alt1",
        "4003": "Industrial-Alt2",
        "4840": "OPC-UA",
        "9600": "EtherNetIP-Alt",
        "18245": "GE-SRTP",
        "18246": "GE-SRTP-Alt",
        "20000": "DNP3",
        "34964": "Profinet-DCP",
        "44818": "EtherNet-IP",
        "47808": "BACnet",
        "55000": "Profinet-RT",
        "55001": "Profinet-IRT",
    }

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
