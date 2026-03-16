"""Public-safe sample prompt library for Dreadnaught Showcase."""

scp_prompts = {}

go_prompts = {
    "storm_glass_observatory": {
        "active": True,
        "category": "showcase",
        "subject": "A lone observer in a weather-beaten coat stands beneath a giant brass telescope.",
        "action": "He adjusts the machine as lightning forks across the horizon.",
        "environment": "Abandoned observatory on a cliff over a black sea.",
        "camera": "{camera}.",
        "medium": "{medium}.",
        "lighting": "{lighting}.",
        "mood": "{mood}.",
        "color": "{color}.",
        "quality": "{quality}.",
        "aspect": "landscape",
        "size": "lg",
        "negPrompt": "blurry, malformed anatomy, duplicate figures, extra limbs, low detail"
    },
    "library_of_embers": {
        "active": True,
        "category": "showcase",
        "subject": "A scholar in soot-stained robes holds a burning manuscript.",
        "action": "Pages lift into the air and become glowing birds.",
        "environment": "Vast ruined library lit by floating embers and broken skylights.",
        "camera": "{camera}.",
        "medium": "{medium}.",
        "lighting": "{lighting}.",
        "mood": "{mood}.",
        "color": "{color}.",
        "quality": "{quality}.",
        "aspect": "portrait",
        "size": "lg"
    },
    "signal_in_the_marsh": {
        "active": True,
        "category": "showcase",
        "subject": "A rusted radio tower rises out of fog.",
        "action": "Blue pulses flicker from its crown as birds scatter through the mist.",
        "environment": "Flooded marsh at dawn with reeds, black water, and distant pylons.",
        "camera": "{camera}.",
        "medium": "{medium}.",
        "lighting": "{lighting}.",
        "mood": "{mood}.",
        "color": "{color}.",
        "quality": "{quality}.",
        "aspect": "wide_portrait",
        "size": "md"
    },
    "cathedral_machine": {
        "active": True,
        "category": "showcase",
        "subject": "A colossal engine of stained glass and iron fills the nave.",
        "action": "Clockwork arms unfold as candles bend in the wind it creates.",
        "environment": "Gothic cathedral repurposed as a forgotten laboratory.",
        "camera": "{camera}.",
        "medium": "{medium}.",
        "lighting": "{lighting}.",
        "mood": "{mood}.",
        "color": "{color}.",
        "quality": "{quality}.",
        "aspect": "landscape",
        "size": "lg"
    },
    "midnight_bus_terminal": {
        "active": True,
        "category": "showcase",
        "subject": "A tired traveler with a silver suitcase waits beneath a cracked departures board.",
        "action": "Rain blows sideways through the broken doors as the lights flicker.",
        "environment": "Empty intercity bus terminal after midnight.",
        "camera": "{camera}.",
        "medium": "{medium}.",
        "lighting": "{lighting}.",
        "mood": "{mood}.",
        "color": "{color}.",
        "quality": "{quality}.",
        "aspect": "landscape",
        "size": "md"
    }
}
