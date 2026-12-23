"""task_signals - filesystem facts read off a record's path. A record's `intent` is
an unchecked comment: nothing here reads prose."""


def _path_is_config_artifact(path):
    # the tails live in the stack profiles (data, one home per skill); a configuration
    # document is a filesystem fact whatever the planned stack, so this joins the UNION
    p = str(path or "").replace("\\", "/").lower()
    name = p.rsplit("/", 1)[-1]
    import stack_profile
    for tail in (str(t).lower() for t in stack_profile.all_words("config_file_tails")):
        stem, dot, extension = tail.rpartition(".")
        if p.endswith(tail) or (
                # environment variants of a data document: application-prod.yml
                stem and dot and extension in ("yml", "yaml", "properties", "toml", "json")
                and name.startswith(stem + "-") and name.endswith("." + extension)):
            return True
    return False
