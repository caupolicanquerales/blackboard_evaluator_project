if self.app_profile == "test":
    return self
required_values = {
    "database_url": self.database_url,
    "auth_jwt_issuer": self.auth_jwt_issuer,
    "auth_jwt_audience": self.auth_jwt_audience,
    "auth_jwt_public_key": self.auth_jwt_public_key,
}
missing_names = [name for name, value in required_values.items() if value is None]
if missing_names:
    raise ValueError(f"missing required settings: {', '.join(missing_names)}")
return self
