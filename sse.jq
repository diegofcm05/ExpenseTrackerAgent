select(. != "" and startswith("data: ")) | ltrimstr("data: ") | fromjson
