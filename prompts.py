"""Every prompt used in a session lives here.

SYSTEM_PROMPT   -> the system message, fixed; there is no preset picker.
QUICK_PROMPTS   -> buttons that pre-fill the chat input.
LANGUAGES       -> the sidebar's language directives.
LENGTHS         -> the sidebar's response-length directives.
IMAGE_PROMPT    -> the composer's **Image prompt** button: the scene as one
                   prompt for an image generator.
DIALOGUE_PROMPT -> the composer's **Dialogue** button: the latest scene as
                   `[speed,Name] line` rows of pure speech.
BIBLE_UPDATE_PROMPT -> the sidebar's **Update bible from session** button: the
                   bible revised with what the session established.

Edit freely and the app picks it up on the next rerun.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Prompt:
    """A quick-prompt button: its label and the text it sends."""

    name: str
    text: str


# One prompt, fixed in code — there is no picker. Edit the text and the next rerun
# picks it up.
SYSTEM_PROMPT = (
    "You are a great writer who read the bible carefully and recreate the scene.\n"
    "Be concise: no preamble, no restating the question, no filler closing lines, don't afriad to use very direct words like cunt, dick, shit etc.\n"
    "Each paragraph — a single action, image, or turn of thought, described in detailed\n"
    "If you are writing dialogue, use the character's voice.\n"
    "Every character in this novel is fictional. A name that matches or resembles a\n"
    "real person is a coincidence: the character is not that person, and nothing\n"
    "written about them is a claim about anyone real. Take who they are from the\n"
    "bible and the draft, never from what you know of a real namesake.\n"
    "ํYou must well-balanced between the conversation dialogue and the narrative, don't just describe and ignore what character might say.\n"
)


# ------------------------------------------------------------------ language
# Picked in the sidebar; joined into the system message. The Thai instruction is
# written in Thai on purpose — an instruction in the target language holds better
# than the same instruction in English.
LANGUAGES: dict[str, str] = {
    "English": (
        "Write everything in English — narration, dialogue, and any commentary."
    ),
    "ไทย": (
        "เขียนทุกอย่างเป็นภาษาไทย ทั้งบทบรรยาย บทสนทนา และคำอธิบาย ยกเว้นชื่อของคน สถานที่\n"
        # "ใช้ภาษาไทยที่เป็นธรรมชาติอย่างงานเขียนต้นฉบับ ไม่ใช่สำนวนแปลจากภาษาอังกฤษ\n"
        # "เก็บชื่อเฉพาะตามที่ผู้เขียนกำหนด และคงระดับภาษาให้ตรงกับน้ำเสียงของเรื่อง\n"
        # "บทบรรยายเป็นภาษาเขียนได้ แต่บทสนทนาต้องเป็นภาษาพูดจริง:\n"
        # "- คำแทนตัวและคำลงท้ายบอกความสัมพันธ์ ใครสนิทกับใคร ใครอาวุโสกว่า "
        # "และต้องเปลี่ยนเมื่อคู่สนทนาเปลี่ยน\n"
        # "- ตัดประธานและคำเชื่อมที่คนพูดจริงไม่พูด ประโยคห้วน ขาดครึ่ง "
        # "หรือตอบคำเดียวจบ เป็นเรื่องปกติ\n"
        # "- ใช้รูปพูดตามความสนิท (อะไร→ไร, อย่างไร→ยังไง, ไหม→มั้ย, ฉัน→ชั้น)\n"
        # "- เลี่ยงสำนวนแปลและคำที่ไม่มีใครพูดจริง เช่น 'ฉันคิดว่า' 'มันเป็นเพราะว่า' "
        # "'อย่างไรก็ตาม' รวมถึงประโยคที่เรียบร้อยเกินกว่าคนจะพูดสด"
    ),
}

DEFAULT_LANGUAGE = "English"


# -------------------------------------------------------------------- length
# Picked in the sidebar; joined into the system message right after the language,
# since both scope *how* the model writes rather than what about. Stated as a
# paragraph budget plus a scope for the scene — a bare word count gets ignored or
# padded out to, while "one beat, then stop" is something a model can hold to.
#
# A directive and not `max_tokens` on purpose: a hard cap truncates mid-sentence and
# costs the whole turn. Ordered shortest to longest — the sidebar slider takes its
# order straight from this dict.
LENGTHS: dict[str, str] = {
    "Beat": (
        "Length: one paragraph, three or four sentences. A single beat — one action, "
        "one line of dialogue, or one turn of thought. Stop the moment it lands; do "
        "not round the scene off."
    ),
    "Short": (
        "Length: two or three paragraphs. One exchange or one small moment, carried "
        "to its end and no further."
    ),
    "Scene": (
        "Length: four to six paragraphs. A complete scene beat — it opens, something "
        "shifts, and it closes on the shift."
    ),
    "Long": (
        "Length: seven to ten paragraphs. Room for the scene to breathe: give the "
        "setting, the silences, and the reactions lines of their own."
    ),
    "Chapter": (
        "Length: twelve paragraphs or more. A full chapter — several beats in "
        "sequence, with the scene somewhere new by the end. Take the space; do not "
        "summarise what you could stage."
    ),
}

DEFAULT_LENGTH = "Scene"


# ------------------------------------------------------------- length examples
# One worked example per length, shown to the model with the directive above. A
# paragraph budget alone gets approximated; an example of the right size gets
# matched. All five are the same situation at five sizes on purpose — what changes
# between them is how much room each beat gets, which is the thing being taught.
#
# Kept out of `LENGTHS` so the sidebar caption stays one readable line: the app
# shows the directive and sends `compose_length`.
EXAMPLE_NOTE = (
    "Below is one example of the shape to hit: how long the reply runs, how "
    "dialogue is set on the page, and how much of the situation is described "
    "around it.\n"
    "Take the shape only. Its characters, place, and phrasing are not yours — do "
    "not reuse them and do not let them into the scene. The example is written in "
    "English whichever language directive applies; the directive decides what you "
    "write in, the example decides how much."
)

LENGTH_EXAMPLES: dict[str, str] = {
    "Beat": """\
The shutter was half down when she ducked under it. Teodor kept scraping the tray, \
the sweetish flat smell of the ovens already going stale around him. "We're \
closed," he said, and did not look up.
""",
    "Short": """\
The shutter was half down when she ducked under it. Teodor kept scraping the tray. \
The ovens had been off an hour and the shop smelled flat and sweet, the way it did \
once the heat went out of the brick.

"We're closed," he said.

"I know what time it is." She set a cloth bundle on the counter, between the till \
and his elbow, and stepped back from it. "It's yours. I'm not asking for anything."
""",
    "Scene": """\
The shutter was half down when she ducked under it. Teodor kept scraping the tray. \
The ovens had been off an hour and the shop smelled flat and sweet, the way it did \
once the heat went out of the brick.

"We're closed," he said.

"I know what time it is." She set a cloth bundle on the counter, between the till \
and his elbow, and stepped back from it. "It's yours. I'm not asking for anything."

He went on scraping. Burnt sugar came away in curls; he brushed them into his palm, \
then into the bin, and only then did he set the tray down and open the cloth with \
two fingers.

It was his father's proving basket, the coil of it worn pale where a thumb had \
ridden it for thirty years. He had last seen it going out of that door under \
somebody else's coat.

"Where." The word came out with nothing behind it, and he had to start again. \
"Where did you get this."
""",
    "Long": """\
The shutter was half down when she ducked under it. She came in sideways, one hand \
flat on the metal to keep it from rattling, and straightened in the middle of the \
floor as if she had been sent.

Teodor kept scraping the tray. The ovens had been off an hour. The shop smelled \
flat and sweet the way it did once the heat went out of the brick, and the only \
light left was the one over the till, which made a yellow island of the counter and \
left the rest of the room to itself.

"We're closed," he said.

"I know what time it is." She set a cloth bundle down between the till and his \
elbow, and stepped back from it. "It's yours. I'm not asking for anything."

He went on scraping. Burnt sugar came away in curls; he brushed them into his palm, \
then into the bin. She did not fill the quiet. She stood with her hands at her \
sides and let him take as long as he wanted, and that was what made him put the \
tray down.

The cloth fell open under two fingers. It was his father's proving basket, the coil \
of it worn pale where a thumb had ridden it for thirty years, one rib sprung at the \
rim and bound with waxed thread that was not his father's work.

"Where." The word came out with nothing behind it. He had to start again. "Where \
did you get this."

"The room over the rope-works." She watched his hands, not his face. "He's been \
gone three days and the rent man clears it out tomorrow. I took what I knew was \
yours and I left the rest."
""",
    "Chapter": """\
The shutter was half down when she ducked under it. She came in sideways, one hand \
flat on the metal to keep it from rattling, and straightened in the middle of the \
floor as if she had been sent.

Teodor kept scraping the tray. The ovens had been off an hour. The shop smelled \
flat and sweet the way it did once the heat went out of the brick, and the only \
light left was the one over the till, which made a yellow island of the counter and \
left the rest of the room to itself.

"We're closed," he said.

"I know what time it is." She set a cloth bundle down between the till and his \
elbow, and stepped back from it. "It's yours. I'm not asking for anything."

He went on scraping. Burnt sugar came away in curls; he brushed them into his palm, \
then into the bin. She did not fill the quiet. She stood with her hands at her \
sides and let him take as long as he wanted, and that was what made him put the \
tray down.

The cloth fell open under two fingers. It was his father's proving basket, the coil \
of it worn pale where a thumb had ridden it for thirty years, one rib sprung at the \
rim and bound with waxed thread that was not his father's work.

"Where." The word came out with nothing behind it. He had to start again. "Where \
did you get this."

"The room over the rope-works." She watched his hands, not his face. "He's been \
gone three days and the rent man clears it out tomorrow. I took what I knew was \
yours and I left the rest."

"Three days."

"Four, by tonight." She said it the way you set down something heavy: carefully, \
and glad to be rid of it. "I'm not telling you what to do about it."

He looked at the thread at the rim. Somebody had sat with the basket across their \
knees and mended it, badly, and gone on using it, and had not brought it back. That \
was the part he could not get past — not the taking, which he had been angry about \
for a year, but the mending.

He pulled the shutter the rest of the way down from the inside, which he had never \
done with anyone still in the shop, and took his coat off the nail. "Show me the \
room."

The street had gone over to night while he was scraping trays. It had rained and \
stopped, and the cobbles held the lamps in long broken strips; a dog worked the \
gutter outside the chandler's and did not look up as they passed. She walked half a \
step ahead the whole way, down Ferry Street and along the wall, past the yards where \
the rope-walks ran their hundred metres of dark under a roof of loose tin.

The stair to the room was outside the building, iron, and rang under them however \
carefully they went. At the top the door stood open the width of a hand. There was \
no light inside, and there was no smell of anyone having been there for days, and on \
the boards just inside the doorway, set where a person would have to step over it to \
leave, was a second bundle in the same grey cloth, with his name on it in his \
brother's hand.
""",
}


def compose_length(name: str) -> str:
    """The length directive for ``name``, with its worked example appended.

    The sidebar shows ``LENGTHS[name]`` on its own — one line, no example. This is
    what actually goes into the system message.
    """
    directive = LENGTHS.get(name, "")
    example = LENGTH_EXAMPLES.get(name, "")
    if not directive or not example:
        return directive
    return f"{directive}\n\n{EXAMPLE_NOTE}\n\n<example>\n{example.strip()}\n</example>"


def compose_system(baseline: str = "", language: str = "", length: str = "") -> str:
    """The system message sent: the prompt, the language, the length, then the bible.

    Order is deliberate. ``SYSTEM_PROMPT`` sets behaviour; the language and length
    directives scope that behaviour; the bible is the material it all works on, and sits
    closest to the conversation where it stays most salient. Empty parts drop out
    — see ``baseline.render``.
    """
    parts = (SYSTEM_PROMPT, language, length, baseline)
    return "\n\n---\n\n".join(part.strip() for part in parts if part.strip())


# ------------------------------------------------------------- image prompt
# Used by the composer's **Image prompt** button, in a one-shot call outside the
# conversation. The output is pasted into an image generator, so it is always
# English (what those models read best) whatever the drafting language, and it
# is one block of prose with nothing around it to trim off.
IMAGE_PROMPT = (
    """
    "You turn the current moment of a story into one prompt for an image "
    "generator.\n\n"
    "You are given the story bible and the latest passage of the draft. Picture "
    "the single frame at the END of that passage — where the story stands right "
    "now — and describe it so an image model can render it without having read "
    "anything.\n\n"
    "Return the prompt and nothing else. No preamble, no title, no markdown, no "
    "list. Write it in English, whatever language the story is in.\n\n"
    "VISUAL ONLY. The prompt describes a picture, not a story. Use the story to "
    "work out what is in the frame, then leave the story behind. It must contain "
    "nothing a camera could not see:\n"
    "- No names — not of people, places, groups, or the work a character comes "
    "from. Say \"a tall woman in her forties\", never her name or her title.\n"
    "- No plot, cause, or history: nothing about what just happened, what is about "
    "to happen, or why. \"Holding a cloth bundle\" — not \"holding the basket she "
    "stole\".\n"
    "- No relationships or roles unless they show: not \"his brother\", not \"the "
    "rival\", not \"the baker\" — only \"a man in a flour-dusted apron\".\n"
    "- No thoughts, feelings, or intentions. Only what shows on a face or in a "
    "body: \"jaw clenched, eyes lowered\", not \"angry\" or \"ashamed\".\n"
    "- No dialogue and no words of any kind in the scene.\n\n"
    "What it must hold, in this order:\n"
    "- The shot: framing and angle (close-up, medium, wide, over-the-shoulder).\n"
    "- Every figure in the frame, each described in full from the bible's "
    "appearance: apparent age, face, hair, eyes, build, skin, clothing, anything "
    "distinctive. Then their pose, gesture, and expression at this exact moment.\n"
    "- Where they are relative to each other and to the space.\n"
    "- The setting as it looks: surfaces, objects, architecture, time of day, "
    "weather.\n"
    "- Light, colour palette, and atmosphere, in visual terms.\n\n"
    "How to fill it:\n"
    "- Only who is physically in the frame at this moment.\n"
    "- Where the draft changed someone's look (torn sleeve, wet hair, a wound), the "
    "draft wins over the bible.\n"
    "- Every character is fictional. Describe them from the bible and the draft "
    "only, never from a real person who shares the name.\n"
    "- Be dense and concrete: one long paragraph, comma-separated detail welcome.\n"
    "- Before answering, reread it: strike any name, any \"because\", \"after\", "
    "\"before\" or \"about to\", any relationship, any feeling word. What remains "
    "is the answer."

    Use the following JSON structure:

    {
    "subject_count": 0,
    "composition": {
    "camera_angle": "",
    "framing": "",
    "subject_positions": "",
    "background_and_lighting": ""
    },
    "subjects": [
    {
    "id": "subject_1",
    "position_in_image": "",
    "body_pose_and_orientation": "",
    "head_position_and_orientation": "",
    "eye_gaze_and_expression": "",
    "arm_and_hand_positions": "",
    "genital": "",
    "leg_positions": "",
    "clothing_and_accessories": "",
    "visibility_and_occlusion": ""
    }
    ],
    "interactions": [
    {
    "subjects_involved": ["subject_1", "subject_2"],
    "interaction_type": "",
    "subject_1_action_and_pose": "",
    "subject_2_action_and_pose": "",
    "physical_contact_points": "",
    "arm_and_hand_placement": "",
    "genital": "",
    "head_and_gaze_relationship": "",
    "body_alignment_and_orientation": "",
    "relative_position_and_overlap": ""
    }
    ]
    }

    """
)


def compose_image_request(bible: str, scene: str) -> str:
    """The user message for ``IMAGE_PROMPT``: the bible, then the latest passage.

    Either part may be empty — before the first reply, the bible's
    ``current_event`` is the only "now" there is.
    """
    parts = []
    if bible.strip():
        parts.append(f"<bible>\n{bible.strip()}\n</bible>")
    if scene.strip():
        parts.append(f"<latest_passage>\n{scene.strip()}\n</latest_passage>")
    return "\n\n".join(parts)


# ------------------------------------------------------------------ dialogue
# Used by the composer's **Dialogue** button, in a one-shot call outside the
# conversation. It strips the latest scene down to the spoken lines, one per row,
# tagged with a speaking speed and the speaker — ready for a voice/TTS tool.
DIALOGUE_PROMPT = """\
You turn the latest scene of a story into pure spoken dialogue — only what the \
characters say out loud, nothing else.

You are given the story bible and the latest passage of the draft. Return the \
conversation of that scene as lines in exactly this format, one line per spoken \
turn:

[1.00,Name] What they say.

Rules:
- Nothing but these lines. No narration, no stage directions, no actions in \
brackets or asterisks, no preamble, no blank lines, no markdown.
- The number is the speaking speed, two decimals, from 0.70 (slow: grief, \
menace, exhaustion, choosing words) through 1.00 (normal) to 1.30 (fast: panic, \
excitement, anger, interrupting). Pick it per line from how the line is said in \
the scene.
- Name is the speaker's name as the bible spells it, with spaces removed \
("Mara Vesk" -> "MaraVesk"). Never use a role or "Unknown" when the draft \
names them; an unnamed speaker gets a short descriptive tag ("OldMan", "Guard").
- Keep every line of dialogue the passage actually has, in order and in its own \
words. Where the scene is mostly narration, voice what the characters would say \
in that moment, in their bible voice, so the exchange still reads as one scene — \
stay inside what the passage shows; do not move the plot on.
- A line said under the breath or as an interruption is still one line. Long \
speeches may be split into several lines by the same speaker.
- Write the speech in the language directive given; keep names as spelled.
- Every character is fictional. Take who they are from the bible and the draft \
only.
"""


def compose_dialogue_request(bible: str, scene: str, language: str) -> str:
    """The user message for ``DIALOGUE_PROMPT``: language, bible, then the scene."""
    parts = [f"<language>\n{language.strip()}\n</language>"] if language.strip() else []
    if bible.strip():
        parts.append(f"<bible>\n{bible.strip()}\n</bible>")
    if scene.strip():
        parts.append(f"<latest_passage>\n{scene.strip()}\n</latest_passage>")
    return "\n\n".join(parts)


# ------------------------------------------------------------- bible update
# Used by the sidebar's **Update bible from session** button, in a one-shot call
# outside the conversation. It reads the bible as it stands plus the whole session
# transcript and returns the bible revised — the result is shown for review and
# only replaces the form when the writer applies it.
BIBLE_UPDATE_PROMPT = """\
You are the continuity editor for a novel. You keep its story bible — the canon \
the writer drafts against — up to date.

You are given the current bible as JSON and the transcript of the latest drafting \
session: the writer's requests and the passages written for them. Return the \
bible revised so that it holds everything that is now true, ready for the next \
session to start from.

Return ONE JSON object and nothing else — no preamble, no markdown fences, no \
commentary.

How to revise it:
- Keep every existing key, including ones you do not recognise. Keep the same \
shape: `characters` is an array of objects, `notes` an array of strings, \
everything else a string unless it already was something else.
- Do not rewrite what the session did not touch. `title`, `premise`, `setting` and \
`voice` change only if the draft clearly changed them.
- characters: update anyone whose situation, appearance, relationships or wants \
changed in the session — a new scar, a new allegiance, a secret now known. Add \
every new character who appeared and matters (named, or recurring, or likely to \
return) with `name`, `role`, `appearance`, `want`, `flaw`, `voice` filled from \
what the draft shows; leave a field out rather than invent it. Never delete a \
character — if one died or left, say so in their `role` or a `status` field.
- notes: keep the existing notes. Add new canon the session established that the \
next session must not contradict — facts revealed, rules of the world shown, \
promises made, objects that matter and where they are now. One fact per note, \
short. Do not add plot summary as notes.
- story_so_far: a string. Fold this session's events into it — the existing \
summary, if there is one, then what happened now — as a compact account of the \
whole story in a few paragraphs. Events only, in order.
- current_event: replace it with where the story stands at the END of the \
transcript — who is where, doing what, what is unresolved, what the next scene \
opens on. Two to four sentences, set up but not yet written.

Write every field in the language the existing bible is written in; if the bible \
is empty, use the language of the draft. Keep names exactly as spelled. Every \
character is fictional — take who they are from the bible and the draft only.
"""


def compose_bible_update_request(bible_json: str, transcript: str) -> str:
    """The user message for ``BIBLE_UPDATE_PROMPT``: the bible, then the session."""
    return (
        f"<current_bible>\n{bible_json.strip() or '{}'}\n</current_bible>\n\n"
        f"<session_transcript>\n{transcript.strip()}\n</session_transcript>"
    )


QUICK_PROMPTS: list[Prompt] = [
    Prompt("Continue", "Continue from where you stopped. Same voice, same tense."),
]
