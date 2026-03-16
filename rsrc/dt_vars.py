"""Public-safe variable and prompt-set data for Dreadnaught Showcase."""

people = ["traveler", "scholar", "observer", "mechanic", "singer"]
got_people = ["wandering knight", "fire prophet", "winter queen"]
office_items = ["typewriter", "desk lamp", "filing cabinet"]
rooms = ["archive room", "control room", "empty chapel"]
maggieMayPrompts = ["late-night memory", "streetlight confession"]
zodiac = ["aries", "taurus", "gemini"]
antagonist = ["the collector", "the witness", "the ruined king"]
clothing_styles = ["weather-beaten coat", "tailored suit", "ash-stained robe"]
outfit = ["simple travel clothes", "ritual garments", "industrial workwear"]
portrait_angles = ["three-quarter portrait", "profile view", "frontal pose"]
car_combat = ["rusted coupe", "black sedan", "desert truck"]
superhero_yearbook = ["masked student", "quiet champion"]
duel_action = ["raise a blade", "aim carefully", "circle warily"]
couture_styles = ["tailored noir", "gothic minimalism", "ritual formalwear"]
editorial_style = ["editorial portrait", "cinematic still", "concept art spread"]
concepts = ["memory", "signal", "departure", "ritual", "machinery"]
monster_style = ["elegant grotesque", "weathered specter", "mechanical revenant"]
architectural_styles = ["gothic", "brutalist", "industrial ruin"]
hangOuts = ["bus terminal", "cliff road", "arcade ruins"]
drugs = ["none"]
font = ["engraved serif", "distressed sans"]
optional_name = []
chaosPhrases = ["violent perspective lines", "monumental scale", "weather-beaten surfaces"]
metalAlbumNames = ["Ash Circuit", "Cathedral Engine", "The Black Departure"]
heavyMetalTropeTemplate = ["storm throne", "iron cathedral", "burning coast"]
players = ["solo figure", "small chorus", "distant witness"]

angle = [
    "extreme low angle, wide 24mm lens, violent perspective distortion",
    "overhead vertigo shot, architecture spiraling beneath the subject",
    "severe dutch angle, foreground debris looming into frame",
    "eye-level cinematic framing with deep focus and layered foreground",
]
medium = [
    "cinematic concept art",
    "oil painting",
    "35mm film still",
    "graphic novel panel",
]
lighting = [
    "storm-lit gloom",
    "soft moonlight",
    "overcast daylight",
    "ember glow",
]
mood = [
    "ominous",
    "melancholic",
    "tense",
    "haunted",
]
color_variants = [
    "desaturated steel blue",
    "amber and black",
    "crimson haze",
    "green fire accents",
]
quality = [
    "high detail",
    "textured",
    "cinematic",
    "atmospheric",
]
wild_angles = [
    "extreme low angle, wide 24mm lens, violent perspective distortion",
    "overhead vertigo shot, architecture spiraling beneath the subject",
    "severe dutch angle, foreground debris looming into frame",
]

tag_to_array = {
    "camera": angle,
    "angle": angle,
    "medium": medium,
    "lighting": lighting,
    "mood": mood,
    "color": color_variants,
    "quality": quality,
    "wild_angles": wild_angles,
}

prompt_sets = {
    "showcase_scene": {
        "observatory": {
            "subject": "lone observer beneath a giant brass telescope",
            "action": "adjusting the machine as lightning forks across the horizon",
            "environment": "abandoned observatory on a cliff above a black sea",
        },
        "library": {
            "subject": "scholar holding a burning manuscript",
            "action": "watching pages turn into glowing birds",
            "environment": "vast ruined library lit by floating embers",
        },
    }
}

negative_prompts = {
    "default": "blurry, duplicate figures, low detail, bad anatomy",
    "photoreal": "plastic skin, cgi sheen, uncanny eyes",
    "landscape": "tiling, muddy distance, oversharpening",
    "architecture": "warped walls, impossible geometry, floating beams",
    "portrait": "extra fingers, distorted face, misaligned eyes",
}

model_prompt_style_map = {
    "flux_dev_showcase.ckpt": "default",
    "qwen_showcase.ckpt": "default",
    "sdxl_showcase.ckpt": "default",
}

_STYLE_FIELD_ORDERS = {
    "default": ["subject", "action", "environment", "camera", "medium", "lighting", "mood", "color", "quality"],
}


def get_prompt_fields_for_style(style_name: str):
    return _STYLE_FIELD_ORDERS.get(style_name, _STYLE_FIELD_ORDERS["default"])
