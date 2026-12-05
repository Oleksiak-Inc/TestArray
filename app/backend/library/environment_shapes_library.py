ENVIRONMENT_SHAPE = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "properties": {
        "Identifier": {
            "type": "string",
            "x-mutability": "immutable",
        },
        "Name": {
            "type": "string",
            "x-mutability": "immutable",
        },
        "CPU": {
            "type": "string",
            "x-mutability": "immutable",
        },
        "GPU": {
            "type": "string",
            "x-mutability": "immutable",
        },
        "RAM": {
            "type": "string",
            "x-mutability": "immutable",
        },
        "Chipset": {
            "type": "string",
            "x-mutability": "immutable",
        },
        "Resolution": {
            "type": "string",
            "x-mutability": "immutable",
        },
        "Keyboard_Layout": {
            "type": "string",
            "x-mutability": "mutable",
        },
        "Control_Input": {
            "type": "string",
            "x-mutability": "mutable",
        },
        "Build": {
            "type": "string",
            "x-mutability": "mutable",
        },
    },
    "required": [
        "Identifier",
        "Name",
        "CPU",
        "GPU",
        "RAM",
        "Chipset",
        "Resolution",
    ],
    "additionalProperties": False,
}
