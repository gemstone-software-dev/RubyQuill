"""Ashes of the Cinder Crown — shared demo / test fiction.

AI-generated short fantasy manuscript used as RubyQuill's canonical fixture
for compile tests, Story Bible examples, and the restoreable demo backup.
Not a real author's work.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.config import Settings, get_settings
from app.fs.annotations import write_annotations_bundle
from app.fs.epub_matter import create_format_folder
from app.fs.lore import create_card
from app.fs.paths import PROJECT_CONFIG_NAME, title_to_slug
from app.fs.project import create_project_layout
from app.fs.scenes import SceneService
from app.fs.styles import migrate_custom_styles
from app.fs.tree import (
    create_node,
    load_manuscript_tree,
    update_folder_meta,
    update_folder_title,
)
from app.uuid7 import uuid7_str

TITLE = "Ashes of the Cinder Crown"
AUTHOR = "Demo Author"
USER_ID = "demo_author"
IMPRINT_NAME = "RubyQuill Demo"
BOOK_SUBTITLE = "A Short Fantasy"
DEDICATION = (
    "For anyone trying the editor for the first time.\n"
    "And for Bramwell, who still needs a new roof."
)
CONTENT_NOTE = (
    "A short fantasy demo manuscript for RubyQuill. Restore this backup "
    "from Project Home to explore the binder, scene HTML, and Story Bible "
    "lore cards.\n\n"
    "It exercises tables, bulleted and numbered lists, block quotes, "
    "Typewriter text, scene and major breaks, a page break, footnotes "
    "(including a repeated citation), cross-references and a named anchor, "
    "a figure and a chapter header image, subtitles and epigraphs, scene "
    "summaries, a comment, web and email links, a book subtitle, sample "
    "ISBNs, a DOCX manuscript contact block, and Print front matter."
)
# Checksum-valid demo ISBN-13s (not real published numbers).
DEMO_ISBNS: list[dict[str, str]] = [
    {"description": "Paperback", "isbn": "978-1-234-56700-2"},
    {"description": "Ebook", "isbn": "978-1-234-56701-9"},
]
# Fictional contact block for DOCX manuscript mode (555-01xx is reserved).
MANUSCRIPT_CONTACT: dict[str, str] = {
    "manuscript_legal_name": "Demo Author",
    "manuscript_pronouns": "they/them",
    "manuscript_address": "1 Anvil Lane\nOakhaven",
    "manuscript_phone": "555-0100",
    "manuscript_email": "author@example.com",
    "manuscript_affiliations": "Oakhaven Scribes’ Guild",
}

# Color figure used in Crossing the Scorched Ford.
DEMO_IMAGE_NAME = "scorched-ford-crest.png"
DEMO_IMAGE_REL = f"assets/images/{DEMO_IMAGE_NAME}"

# Binder leaf between scenes; not a key in SCENE_BODIES.
MAJOR_BREAK = "Major Break"
ANCHOR_JAW_SCAR = "jaw-scar"
# Chapter ids do not exist until seeding; bodies carry this token instead.
_CHAPTER_TOKEN = "rq-demo-chapter:"
_CHAPTER_TOKEN_RE = re.compile(re.escape(_CHAPTER_TOKEN) + r'([^"]+)')


def _p(*parts: str) -> str:
    """Join paragraph HTML with Normal style."""
    return "".join(f'<p data-rq-style="normal">{part}</p>' for part in parts)


def _em(text: str) -> str:
    return f"<em>{text}</em>"


def _strong(text: str) -> str:
    return f"<strong>{text}</strong>"


def _fn_ref(fn_id: str) -> str:
    """Inline footnote reference (visible label rewritten at compile)."""
    return (
        f'<sup data-rq-fn-ref="{fn_id}" class="rq-footnote">'
        f'<a href="#fn-{fn_id}" role="doc-noteref">[{fn_id}]</a></sup>'
    )


def _fn_aside(fn_id: str, body: str) -> str:
    return (
        f'<aside id="fn-{fn_id}" data-rq-fn-id="{fn_id}" role="doc-footnote">'
        f"<p>{body}</p></aside>"
    )


def _footnotes(*asides: str) -> str:
    return (
        '<div class="rq-footnotes" data-rq-footnotes="true">'
        + "".join(asides)
        + "</div>"
    )


def _anchor(name: str) -> str:
    return f'<span data-rq-anchor="{name}" id="rq-{name}"></span>'


def _xref(kind: str, target: str, label: str, fmt: str) -> str:
    return (
        f'<a data-rq-xref="{kind}" data-rq-target="{target}" '
        f'data-rq-format="{fmt}">{label}</a>'
    )


def _chapter_xref(chapter_title: str) -> str:
    return _xref("chapter", f"{_CHAPTER_TOKEN}{chapter_title}", chapter_title, "both")


def _ol(*items: str, start: int | None = None) -> str:
    start_attr = f' start="{start}"' if start is not None else ""
    return (
        f"<ol{start_attr}>"
        + "".join(f"<li><p>{item}</p></li>" for item in items)
        + "</ol>"
    )


SCENE_BODIES: dict[str, str] = {
    "The Burnt Ledger": _p(
        "Rain hissed against the shuttered windows of the Rusty Anvil, carrying with it the faint, metallic tang of distant ash. Kaelen Vance sat near the hearth, turning a tarnished silver sovereign between his scarred knuckles while the tavern’s remaining patrons spoke in hushed, uneasy murmurs.",
        "Across the trestle table, Seraphina Thorne unrolled a scorched parchment and pinned its curling corners beneath two pewter tankards. She adjusted her brass-rimmed spectacles and tapped the ink-smudged columns with the tip of a charcoal pencil.",
        "“Three farms in the lower valley before the first frost,” Seraphina said, her voice brisk and precise. “Two grain barges on the river last fortnight. And now the council’s own watchtower on High Ridge. Vaelith isn’t foraging anymore, Kaelen. He’s clearing the borders.”",
        "Kaelen leaned forward, squinting at the ledger’s surviving entries. The Reeve of Oakhaven had kept meticulous records until the fire reached his desk.",
    )
    + (
        "<table>"
        "<tbody>"
        "<tr>"
        "<th><p>Date</p></th>"
        "<th><p>Site</p></th>"
        "<th><p>Losses Recorded</p></th>"
        "<th><p>Status</p></th>"
        "</tr>"
        "<tr>"
        "<td><p>14th of Harvest</p></td>"
        "<td><p>Millbrook Steading</p></td>"
        "<td><p>Twelve cattle, northern barn</p></td>"
        "<td><p>Abandoned</p></td>"
        "</tr>"
        "<tr>"
        "<td><p>29th of Harvest</p></td>"
        "<td><p>Redwater Crossing</p></td>"
        "<td><p>Two barges, winter wheat</p></td>"
        "<td><p>Sunk</p></td>"
        "</tr>"
        "<tr>"
        "<td><p>6th of Frostfall</p></td>"
        "<td><p>High Ridge Watch</p></td>"
        "<td><p>Timber palisade, signal bell</p></td>"
        "<td><p>Razed</p></td>"
        "</tr>"
        "</tbody>"
        "</table>"
    )
    + _p(
        "Nailed to the post behind her, the council’s notice had already gone soft in the damp:",
    )
    + (
        '<pre data-rq-style="typewriter"><code>'
        "BY ORDER OF THE COUNCIL OF OAKHAVEN\n"
        "  FOUR HUNDRED CROWNS\n"
        "  for the head of the wyrm VAELITH\n"
        "Inquire at the Reeve’s Hall."
        "</code></pre>"
    )
    + _p(
        # Footnote 1 appears twice (multi-reference); footnote 2 is distinct.
        f"“They’re calling it the Ember Tithe{_fn_ref('1')},” Kaelen muttered. "
        f"“Pay in livestock and iron, or pay in roofs.”",
        f"“The council offered four hundred crowns{_fn_ref('2')} for the wyrm’s head,” "
        f"Seraphina replied, folding the ledger neatly into her satchel. "
        f"“Half from the treasury, half pledged by the merchants’ guild. "
        f"Which means we have enough coin for winter—assuming we survive Mount Pyre.”",
        f"Kaelen slipped the silver sovereign into his coat pocket and stood. "
        f"“Coin spends poorly in a grave, Sera. Come on. Before we climb any mountain, "
        f"we need a blade that won’t melt in the beast’s throat.” "
        f"He glanced again at the Ember Tithe{_fn_ref('1')} columns and shook his head.",
    )
    + _footnotes(
        _fn_aside(
            "1",
            "Local slang for Vaelith’s border levies: livestock and iron, or roofs.",
        ),
        _fn_aside(
            "2",
            "Half from the treasury, half pledged by the merchants’ guild.",
        ),
    ),
    "Cold-Iron and Ash": _p(
        "The smithy at the eastern edge of Oakhaven had once been the loudest building in the valley. Now its slate roof sagged under a crust of blackened soot, and only a single small brazier glowed inside the doorway.",
        "Bramwell Oakhart looked up from his workbench as Kaelen and Seraphina stepped out of the rain. The old blacksmith’s left forearm was wrapped in pale linen, a souvenir from the night Vaelith had skimmed the rooftops.",
        "“Heard the council hired hunters,” Bramwell grunted, setting down a rasp. “Didn’t expect it to be you two. Still chasing ghosts, Kaelen?”",
        "“Only the ones that breathe fire,” Kaelen said. He laid a leather-wrapped pouch on the anvil. “We need the cold-iron head you forged during the border wars. The long leaf-blade.”",
        "Bramwell’s jaw tightened. For a long moment, the only sound was the crackle of charcoal in the brazier. Then he reached beneath the workbench and drew out a bundle wrapped in oiled wool. When he peeled the cloth back, the spearhead gleamed a dull, storm-blue gray—dense, unreflective, and cold enough to draw frost from the damp air.",
        f"“Tempered in spring water and salt,” Bramwell said softly. “Normal steel softens when dragonfire washes over it. Cold-iron drinks the heat instead. It’ll hold an edge long enough for one clean thrust—{_em('if')} you find a gap in the armor.”",
        "“We’ve read the old bestiaries,” Seraphina said, leaning closer to examine the bevel. “Drakes shed their belly scales every century.”",
        f"{_anchor(ANCHOR_JAW_SCAR)}“Vaelith didn’t shed his,” Bramwell corrected, tapping his bandaged arm. “Twenty years ago, my brother put a ballista bolt into the hollow beneath the beast’s jaw. Didn’t kill him, just pried loose a plate the size of a buckler. The flesh grew back pale and scarred. Aim there, Kaelen—and don’t miss, because he remembers iron.”",
    ),
    "Crossing the Scorched Ford": _p(
        "Two days north of Oakhaven, the green hills died. The road dipped into the Ashen March, a wide basin where the grass had been baked to brittle wire and the birch groves stood like rows of charcoal ribs against a pewter sky.",
        "Kaelen led their pack mule across the shallow stones of the Scorched Ford, keeping the newly hafted cold-iron spear slung high across his shoulders. Every gust of wind lifted gray powder from the banks, coating their cloaks and stinging their eyes.",
        "Halfway across the flats, they paused beside a collapsed milestone carved with the worn crest of the old mountain kings. Seraphina knelt to check the straps of her alchemical panniers, reciting her inventory beneath her breath—a habit Kaelen knew meant she was nervous.",
    )
    + (
        '<p data-rq-style="normal">'
        '<span data-rq-figure="" data-align="center" '
        'data-caption="The worn crest of the old mountain kings" '
        'class="rq-figure rq-figure-center">'
        f'<img src="{DEMO_IMAGE_REL}" alt="Crest of the old mountain kings" />'
        '<span data-rq-caption="">The worn crest of the old mountain kings</span>'
        "</span></p>"
    )
    + (
        '<ul data-rq-list-style="disc">'
        f"<li><p>Six glass phials of {_strong('rime-salts')}, stoppered with wax</p></li>"
        "<li><p>Three lengths of braided hemp rope and iron pitons</p></li>"
        "<li><p>One brass storm-lantern with spare whale oil</p></li>"
        "<li><p>Four bundles of dampened wool cloth for smoke masks</p></li>"
        "</ul>"
    )
    + _p(
        "“Still think the council’s chronicles lied to us?” Kaelen asked, scanning the jagged silhouette of Mount Pyre rising ahead through the mist.",
        "Seraphina buckled the pannier shut and pulled a slim, leather-bound notebook from her belt. “Not lied—just forgot the parts that frightened them. Listen to what the last Warden of the Peak wrote before the mines were sealed:”",
    )
    + (
        '<blockquote data-rq-style="block_quote">'
        "<p>“Do not mistake the great wyrm for a hound of the hills. A beast hunts until its belly is full; Vaelith hoards quiet as jealously as gold. Where he sleeps, the stone itself turns to glass, and no bird dares cross the rim of the crater.”</p>"
        "</blockquote>"
    )
    + _p(
        "“The first three rules are torn away,” she added, turning the page. “The rest survive:”",
    )
    + _ol(
        "Carry no open flame past the treeline.",
        "Speak no names inside the crater.",
        "Leave the gold where it lies.",
        start=4,
    )
    + _p(
        "“Poetic,” Kaelen said dryly, taking the mule’s reins again. “Let’s hope he’s still asleep when we knock.”",
    ),
    "Shadows Beneath the Ridge": _p(
        "Dusk fell hard in the foothills, turning the volcanic scree from iron-gray to bruised violet. They tethered the mule in a sheltered overhang half a mile below the treeline and made a cold camp—no fire, no lantern, only salted beef and flat bread washed down with tepid water.",
        f"Kaelen was checking the bindings on his spear shaft when the wind shifted. A heavy, sulfur-sweet warmth rolled down from the summit, followed by a rhythmic {_em('thrum')} that vibrated through the soles of their boots.",
        "“Down!” Kaelen hissed, dragging Seraphina back beneath the ledge of basalt.",
        "Above them, a vast silhouette blotted out the early stars. Vaelith did not flap like a hawk; he sailed on the rising thermals, wings wide as a galleon’s mainsail, embers drifting like dying fireflies from the vents along his ribs. The air smelled sharply of ozone and hot forge-slag. For ten agonizing heartbeats, the shadow lingered over the ridge—then banked slowly back toward the upper peak.",
        "Neither of them moved until the beating of the wings faded into the mountain wind.",
    ),
    "Shadows Beneath the Ridge (cont)": _p(
        "“He’s larger than the ledger made him sound,” Seraphina whispered, her knuckles white around her cloak.",
        "“Bigger target,” Kaelen murmured, though his pulse was hammering against his ribs. “He returns to the crater before midnight. That gives us an hour to reach the western fissure and set your rime-salts before he settles.”",
    ),
    "The Moonrise Climb": _p(
        "By moonrise, the ridge was silent once more. They left the mule behind with enough oats for three days, tied their dampened wool masks around their throats, and began the climb toward the dark mouth of Mount Pyre.",
    ),
    "The Obsidian Mouth": _p(
        "The western fissure was barely wide enough for two people to walk abreast, yet the rock walls were smooth as polished mirrors. Centuries of dragonfire had vitrified the granite into dark, rippling sheets of dragon-glass that threw back distorted reflections of Seraphina’s hooded lantern.",
        "Every breath tasted of dry dust and warm copper. As they descended deeper into the mountain’s ribs, the cold night air gave way to a steady, pulsing heat rising from the depths below.",
        "“Here,” Seraphina whispered, halting where the narrow tunnel widened into a pillared gallery. “If he charges up this passage, he’ll have to fold his wings. The bottleneck slows him down.”",
        "She ran through the plan under her breath, the way she always did:",
    )
    + _ol(
        "Wedge two phials into the arch.",
        "Run copper wire between the seals.",
        "Be behind a pillar before he breathes.",
    )
    + _p(
        "Working swiftly in the dim amber glow, she wedged two glass phials of rime-salts into crevices along the basalt arch, connecting their wax seals with a taut length of copper wire. Kaelen stood watch at the threshold, spear lowered, listening to the slow, subterranean rumble echoing up from the heart of the peak.",
        "“If that wire snaps,” Kaelen said quietly, “how much cold are we talking about?”",
        "“Enough to crack hot iron,” Seraphina replied, wiping sweat from her brow. “And more than enough to turn a breath of flame back into steam. Just make sure you’re behind a pillar when it blows.”",
        "Kaelen nodded once. Ahead, a faint orange radiance pulsed against the obsidian walls, bright as a banked furnace. They shuttered the lantern and stepped toward the light.",
    ),
    "The Hoard of Forgotten Kings": _p(
        "The gallery opened onto a vaulted cathedral of black stone so vast its ceiling vanished into swirling haze. Below the ledge lay the fabled hoard—not neat chests of gleaming coin, as tavern songs promised, but a fused glacier of melted crowns, twisted shields, and rivulets of tarnished silver frozen mid-flow.",
        "Coiled atop the highest mound of slag lay Vaelith the Ash-Winged. 🐉",
        "In repose, the dragon resembled a ridge of cooling lava. Jagged spines ran along his neck, and faint fissures of dull gold glowed between his iron-dark scales whenever his massive chest rose and fell. As Kaelen eased one boot onto the gravel floor, a single pebble skittered down the slope.",
        "An eyelid slid open. Beneath it burned an iris the color of molten brass.",
        f"“{_em('Iron,')}” a voice rumbled—not through the ears alone, but vibrating straight through the marrow of their bones. Smoke curled lazily from Vaelith’s nostrils as his horned head lifted from the gold. “And salt. The little valley-folk grow bold when the snows come early.”",
        "Kaelen froze, every muscle coiled, while Seraphina’s hand crept slowly toward the remaining phials at her belt.",
        "“We’re not here to bargain, wyrm,” Kaelen called out, letting his voice ring clear across the cavern. “The valley is done paying your tithe.”",
        "Vaelith let out a low, rattling hiss that sounded uncomfortably like laughter. Orange light flared deep in his gullet, illuminating the jagged seam of pale scar tissue right beneath his jaw—just where Bramwell had promised."
        + _fn_ref("3"),
        "“Then come,” Vaelith purred, unfurling wings that scraped the cavern walls. “And add your bones to the crown.”",
    )
    + _footnotes(
        _fn_aside(
            "3",
            "Bramwell’s warning: see "
            + _xref("anchor", ANCHOR_JAW_SCAR, ANCHOR_JAW_SCAR, "label")
            + ".",
        ),
    ),
    "The Shattered Scale": _p(
        "White-hot fire roared across the cavern floor before Kaelen had taken two strides. He dove behind a fallen granite column as the torrent washed past, blistering the paint from his leather vambraces and turning the loose gravel into glowing beads.",
        "“Now, Sera!” Kaelen roared over the thunder of flames.",
        "From the upper gallery, Seraphina hurled two phials of rime-salts straight into the heart of the blaze. The glass shattered with twin cracks like rifle shots. Instantly, a blooming cloud of freezing turquoise vapor swallowed the fire, colliding with the superheated air in a deafening shockwave that shook stalactites loose from the roof.",
        "Vaelith recoiled with a furious shriek, blinded by the billowing steam and hissing as frost rimed his scorched snout. Thrashing blindly, the dragon surged forward toward the narrow gallery—straight into the copper tripwire.",
        "The second pair of phials burst right beneath his chest. Thick rime snapped across Vaelith’s forelegs, locking his claws momentarily to the vitrified stone. He reared back to shatter the ice, exposing the pale, unarmored hollow beneath his throat.",
        "Kaelen did not hesitate. Vaulting over the melted ridge of gold, he sprinted through the scalding mist, planted his boot against a jutting rib of obsidian, and drove the cold-iron spear upward with every ounce of strength in his shoulders.",
        "The storm-blue metal sank deep. Vaelith arched high, a terrible, resonant cry shaking dust from the mountain’s roots. Flame sputtered weakly from his jaws—not white, not gold, only a shower of dying sparks. For three terrible seconds, Kaelen clung to the shaft as the great beast thrashed; then, with a shudder like a collapsing tower, Vaelith crashed onto the bed of ruined gold and lay still.",
    ),
    "Dawn Over Oakhaven": _p(
        "By the time they climbed back out of the western fissure, the first silver line of dawn was breaking above the eastern hills. The mountain behind them groaned softly as the glass caverns began to cool, venting one last thin plume of white steam into the crisp autumn sky.",
        "Kaelen sat on a flat boulder beside the trail, wrapping a strip of clean linen around a blistered palm. Across from him, Seraphina knelt beside a small canvas bundle containing a single blackened horn-tip—proof enough for the Reeve and the merchants’ guild.",
        "“We left a kingdom’s worth of gold down there,” Seraphina observed, though there was no regret in her voice.",
        "“Let the mountain keep it,” Kaelen said, looking down across the Ashen March. Far in the distance, faint wisps of gray hearth-smoke were already rising from the chimneys of Oakhaven—ordinary, peaceful smoke from kitchen fires and warm ovens. “Gold’s heavy. And Bramwell’s smithy needs a new roof more than we need cursed crowns.”"
        + _fn_ref("4"),
        "Seraphina smiled, smudging soot across her cheek as she tucked her spectacles back into her coat. She offered Kaelen a hand and hauled him to his feet.",
        "Together, they started down the winding ridge toward the waiting mule, stepping out of the long shadow of Mount Pyre and into the clear, cold light of morning.",
    )
    + _footnotes(
        _fn_aside(
            "4",
            "The smithy roof first sags in " + _chapter_xref("Smoke on the Ridge") + ".",
        ),
    ),
}


# Optional folder keys (``subtitle``, ``epigraph_quote``, ``epigraph_attribution``,
# ``header_image``) are passed through to ``update_folder_meta``.
MANUSCRIPT: list[dict[str, Any]] = [
    {
        "title": "Part I: The Ember Tithe",
        "subtitle": "Oakhaven",
        "chapters": [
            {
                "title": "Smoke on the Ridge",
                "header_image": DEMO_IMAGE_REL,
                "scenes": ["The Burnt Ledger", "Cold-Iron and Ash"],
            },
            {
                "title": "The Ashen March",
                "scenes": [
                    "Crossing the Scorched Ford",
                    "Shadows Beneath the Ridge",
                    "Shadows Beneath the Ridge (cont)",
                    "The Moonrise Climb",
                ],
            },
        ],
    },
    {
        "title": "Part II: The Cinder Crown",
        "subtitle": "Mount Pyre",
        "epigraph_quote": "Where he sleeps, the stone itself turns to glass.",
        "epigraph_attribution": "The last Warden of the Peak",
        "chapters": [
            {
                "title": "Into the Glass Caverns",
                "subtitle": "The western fissure",
                "scenes": ["The Obsidian Mouth", "The Hoard of Forgotten Kings"],
            },
            {
                "title": "Blood and Starlight",
                "epigraph_quote": "Coin spends poorly in a grave.",
                "epigraph_attribution": "Kaelen Vance",
                "scenes": ["The Shattered Scale", MAJOR_BREAK, "Dawn Over Oakhaven"],
            },
        ],
    },
]

_FOLDER_META_KEYS = ("subtitle", "epigraph_quote", "epigraph_attribution", "header_image")

# Inspector Meta / Summary sidecar fields.
SCENE_META: dict[str, dict[str, str]] = {
    "The Burnt Ledger": {
        "pov": "Kaelen Vance",
        "setting": "Oakhaven",
        "summary": "Seraphina lays out the Ember Tithe losses; the council posts a bounty.",
    },
    "Cold-Iron and Ash": {
        "pov": "Kaelen Vance",
        "setting": "Oakhaven",
        "summary": "Bramwell hands over the cold-iron spearhead and names the scar beneath Vaelith’s jaw.",
    },
    "Crossing the Scorched Ford": {
        "pov": "Kaelen Vance",
        "setting": "Ashen March",
        "summary": "The hunters cross the ash flats and read the Warden’s rules.",
    },
    "Shadows Beneath the Ridge": {
        "pov": "Kaelen Vance",
        "setting": "Mount Pyre",
        "summary": "Vaelith passes overhead while the hunters hide in a cold camp.",
    },
    "Shadows Beneath the Ridge (cont)": {
        "pov": "Kaelen Vance",
        "setting": "Mount Pyre",
        "summary": "Kaelen sets the hour for the climb to the western fissure.",
    },
    "The Moonrise Climb": {
        "pov": "Kaelen Vance",
        "setting": "Mount Pyre",
        "summary": "They leave the mule and start up the mountain.",
    },
    "The Obsidian Mouth": {
        "pov": "Seraphina Thorne",
        "setting": "Mount Pyre",
        "summary": "Seraphina rigs the rime-salt trap in the glass gallery.",
    },
    "The Hoard of Forgotten Kings": {
        "pov": "Kaelen Vance",
        "setting": "Mount Pyre",
        "summary": "Vaelith wakes on his hoard and shows the scar Bramwell described.",
    },
    "The Shattered Scale": {
        "pov": "Kaelen Vance",
        "setting": "Mount Pyre",
        "summary": "The trap springs and Kaelen drives the spear home.",
    },
    "Dawn Over Oakhaven": {
        "pov": "Seraphina Thorne",
        "setting": "Ashen March",
        "summary": "The hunters leave the gold and walk home at dawn.",
    },
}

BACK_MATTER_TITLE = "About This Demo"
BACK_MATTER_BODY = (
    _p(
        'This story ships with <a href="https://rubyquill.org">RubyQuill</a>, '
        "a local story IDE from Gemstone Software.",
        'The <a href="https://docs.rubyquill.org">user manual</a> covers every '
        "feature this demo touches.",
    )
    + '<hr data-rq-break="page" />'
    + _p(
        "Questions about the demo? Write to "
        '<a href="mailto:demo@example.com">the demo desk</a>.',
    )
)
BACK_MATTER_SUMMARY = "Links to the RubyQuill site, the manual, and a contact address."

# One open comment, re-anchored by quote when the scene opens.
DEMO_COMMENT: dict[str, str] = {
    "scene": "The Burnt Ledger",
    "quote": "Pay in livestock and iron, or pay in roofs.",
    "body": "Strong line. Consider echoing “roofs” when Bramwell’s smithy comes up at the end.",
}


LORE_CARDS = [
    {
        "category": "character",
        "name": "Kaelen Vance",
        "aliases": ["Kaelen"],
        "role": "Protagonist",
        "include_in_glossary": True,
        "glossary_blurb": "Scarred hunter hired to end the Ember Tithe.",
        "attributes": {"affiliation": "Oakhaven", "weapon": "Cold-iron spear"},
        "description": (
            "<p>A veteran of the border wars who still keeps a tarnished silver "
            "sovereign turning between scarred knuckles. Practical, dry-witted, "
            "and unwilling to pay Mount Pyre in roofs or graves.</p>"
        ),
        "backstory": (
            "<p>Once chased ghosts for coin; now chases the only kind that "
            "breathes fire.</p>"
        ),
    },
    {
        "category": "character",
        "name": "Seraphina Thorne",
        "aliases": ["Seraphina", "Sera"],
        "role": "Protagonist",
        "include_in_glossary": True,
        "glossary_blurb": "Alchemist and chronicler who packs rime-salts for dragons.",
        "attributes": {
            "affiliation": "Oakhaven",
            "specialty": "Rime-salts & field alchemy",
        },
        "description": (
            "<p>Brass-rimmed spectacles, charcoal pencil, and a satchel full of "
            "glass phials. Reads scorched ledgers the way other people read maps.</p>"
        ),
        "backstory": "",
    },
    {
        "category": "character",
        "name": "Bramwell Oakhart",
        "aliases": ["Bramwell"],
        "role": "Supporting",
        "include_in_glossary": True,
        "glossary_blurb": "Oakhaven’s blacksmith and keeper of the cold-iron leaf-blade.",
        "attributes": {"affiliation": "Oakhaven", "craft": "Cold-iron"},
        "description": (
            "<p>Old smith with a linen-wrapped forearm from the night Vaelith "
            "skimmed the rooftops. Forged the storm-blue spearhead during the "
            "border wars.</p>"
        ),
        "backstory": (
            "<p>His brother once put a ballista bolt into the hollow beneath "
            "Vaelith’s jaw, prying loose a plate the size of a buckler.</p>"
        ),
    },
    {
        "category": "character",
        "name": "Vaelith",
        "aliases": ["Vaelith the Ash-Winged", "the wyrm", "the great wyrm"],
        "role": "Antagonist",
        "include_in_glossary": True,
        "glossary_blurb": "The Ash-Winged wyrm who levies the Ember Tithe from Oakhaven.",
        "attributes": {"lair": "Mount Pyre", "weakness": "Scar beneath the jaw"},
        "description": (
            "<p>Wings wide as a galleon’s mainsail; iron-dark scales with dull "
            "gold fissures. Hoards quiet as jealously as gold. Where he sleeps, "
            "stone turns to glass.</p>"
        ),
        "backstory": (
            "<p>Twenty years before the hunt, a ballista bolt left a pale scar "
            "of unarmored flesh beneath his jaw—the only gap cold-iron can find.</p>"
        ),
    },
    {
        "category": "location",
        "name": "Oakhaven",
        "aliases": [],
        "role": "Setting",
        "include_in_glossary": True,
        "glossary_blurb": "Valley town paying the Ember Tithe in livestock, iron, and roofs.",
        "attributes": {"region": "Lower valley"},
        "description": (
            "<p>Home of the Rusty Anvil tavern, Bramwell’s soot-crusted smithy, "
            "and a council desperate enough to offer four hundred crowns for a "
            "dragon’s head.</p>"
        ),
        "backstory": "",
    },
    {
        "category": "location",
        "name": "Mount Pyre",
        "aliases": ["the Peak"],
        "role": "Setting",
        "include_in_glossary": True,
        "glossary_blurb": "Volcanic peak whose glass caverns hide Vaelith’s hoard.",
        "attributes": {"feature": "Western fissure / glass caverns"},
        "description": (
            "<p>Centuries of dragonfire have vitrified its granite into "
            "dragon-glass. The western fissure bottlenecks any winged charge.</p>"
        ),
        "backstory": "",
    },
    {
        "category": "location",
        "name": "Ashen March",
        "aliases": ["Scorched Ford"],
        "role": "Setting",
        "include_in_glossary": True,
        "glossary_blurb": "Scorched basin between Oakhaven and Mount Pyre.",
        "attributes": {"terrain": "Ash flats & volcanic scree"},
        "description": (
            "<p>Green hills die into brittle wire grass and charcoal birch "
            "ribs. The Scorched Ford crosses shallow stones beneath a pewter sky.</p>"
        ),
        "backstory": "",
    },
    {
        "category": "lore",
        "name": "Ember Tithe",
        "aliases": ["the Tithe"],
        "role": "Concept",
        "include_in_glossary": True,
        "glossary_blurb": "Vaelith’s levy: pay in livestock and iron, or pay in roofs.",
        "attributes": {},
        "description": (
            "<p>Farms, barges, and the High Ridge watchtower burned as the "
            "wyrm stopped foraging and began clearing the borders.</p>"
        ),
        "backstory": "",
    },
    {
        "category": "lore",
        "name": "Cold-iron",
        "aliases": ["cold iron", "leaf-blade"],
        "role": "Artifact",
        "include_in_glossary": True,
        "glossary_blurb": "Storm-blue spearhead tempered to drink dragonfire instead of softening.",
        "attributes": {"maker": "Bramwell Oakhart"},
        "description": (
            "<p>Tempered in spring water and salt. Holds an edge long enough "
            "for one clean thrust—if aimed at a gap in the armor.</p>"
        ),
        "backstory": "",
    },
]


def apply_project_metadata(
    root: Path,
    *,
    owner: str | None = None,
) -> dict[str, Any]:
    """Write demo export metadata into ``rq.project_config.json``."""
    cfg_path = root / PROJECT_CONFIG_NAME
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    cfg["author"] = AUTHOR
    cfg["owner"] = owner or USER_ID
    cfg["book_title"] = TITLE
    cfg["book_subtitle"] = BOOK_SUBTITLE
    cfg["content_note"] = CONTENT_NOTE
    cfg["dedication"] = DEDICATION
    cfg["copyright"] = AUTHOR
    cfg["imprint_name"] = IMPRINT_NAME
    cfg["isbns"] = [dict(row) for row in DEMO_ISBNS]
    cfg["isbn"] = DEMO_ISBNS[0]["isbn"]
    cfg.update(MANUSCRIPT_CONTACT)
    styles = migrate_custom_styles(cfg.get("custom_styles"))
    styles["paragraph"]["chapter_title"]["attrs"]["small_caps"] = True
    cfg["custom_styles"] = styles
    cfg["scene_breaks_as_scenes"] = True
    cfg["updated_at"] = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    cfg_path.write_text(
        json.dumps(cfg, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return cfg


def _apply_folder_meta(folder_dir: Path, spec: dict[str, Any]) -> None:
    fields = {key: spec[key] for key in _FOLDER_META_KEYS if key in spec}
    if fields:
        update_folder_meta(folder_dir, **fields)


def seed_manuscript(
    slug: str,
    root: Path,
    settings: Settings | None = None,
    *,
    user_id: str | None = None,
) -> dict[str, str]:
    """Fill the project binder with the Cinder Crown manuscript tree + bodies.

    Returns scene ids keyed by scene title.
    """
    settings = settings or get_settings()
    actor = user_id or USER_ID
    tree = load_manuscript_tree(slug)
    section0 = tree.root.children[0]
    chapter0 = section0.children[0]  # type: ignore[union-attr]
    scene0 = chapter0.children[0]  # type: ignore[union-attr]

    scenes = SceneService(settings)
    chapter_ids: dict[str, str] = {}
    scene_ids: dict[str, str] = {}

    for part_index, part in enumerate(MANUSCRIPT):
        if part_index == 0:
            sec_id = section0.id  # type: ignore[union-attr]
            update_folder_title(root / "manuscript" / sec_id, part["title"])
        else:
            sec_id = create_node(
                slug,
                kind="section",
                parent_relpath="manuscript",
                title=part["title"],
                settings=settings,
            )["node"]["id"]
        _apply_folder_meta(root / "manuscript" / sec_id, part)

        for chapter_index, chapter in enumerate(part["chapters"]):
            if part_index == 0 and chapter_index == 0:
                ch_id = chapter0.id  # type: ignore[union-attr]
                update_folder_title(
                    root / "manuscript" / sec_id / ch_id, chapter["title"]
                )
            else:
                ch_id = create_node(
                    slug,
                    kind="chapter",
                    parent_relpath=f"manuscript/{sec_id}",
                    title=chapter["title"],
                    settings=settings,
                )["node"]["id"]
            chapter_ids[chapter["title"]] = ch_id
            _apply_folder_meta(root / "manuscript" / sec_id / ch_id, chapter)

            parent_relpath = f"manuscript/{sec_id}/{ch_id}"
            for title in chapter["scenes"]:
                if title == MAJOR_BREAK:
                    create_node(
                        slug,
                        kind="break",
                        parent_relpath=parent_relpath,
                        settings=settings,
                    )
                    continue
                if not scene_ids:
                    scene_id = scene0.id  # type: ignore[union-attr]
                else:
                    scene_id = create_node(
                        slug,
                        kind="scene",
                        parent_relpath=parent_relpath,
                        title=title,
                        settings=settings,
                    )["node"]["id"]
                body = _CHAPTER_TOKEN_RE.sub(
                    lambda m: chapter_ids[m.group(1)], SCENE_BODIES[title]
                )
                scenes.checkpoint(
                    actor, slug, scene_id, body, title=title, git_commit=False
                )
                scenes.update_meta(slug, scene_id, SCENE_META[title])
                scene_ids[title] = scene_id
    return scene_ids


def seed_back_matter(
    slug: str,
    settings: Settings | None = None,
    *,
    user_id: str | None = None,
) -> str:
    """Add the linked back-matter scene and return its id."""
    settings = settings or get_settings()
    actor = user_id or USER_ID
    scene_id = create_node(
        slug,
        kind="scene",
        parent_relpath="back_matter/default",
        title=BACK_MATTER_TITLE,
        settings=settings,
    )["node"]["id"]
    scenes = SceneService(settings)
    scenes.checkpoint(
        actor, slug, scene_id, BACK_MATTER_BODY, title=BACK_MATTER_TITLE
    )
    scenes.update_meta(slug, scene_id, {"summary": BACK_MATTER_SUMMARY})
    return scene_id


def seed_comment(
    slug: str,
    scene_ids: dict[str, str],
    settings: Settings | None = None,
    *,
    user_id: str | None = None,
) -> None:
    """Write the demo comment sidecar (no request user exists at seed time)."""
    actor = user_id or USER_ID
    scene_id = scene_ids[DEMO_COMMENT["scene"]]
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    annotation_id = uuid7_str()
    write_annotations_bundle(
        slug,
        scene_id,
        [
            {
                "version": 1,
                "id": annotation_id,
                "review_id": None,
                "scene_id": scene_id,
                "kind": "comment",
                "author_id": actor,
                "author_display": actor,
                "created_at": now,
                "updated_at": now,
                "body": DEMO_COMMENT["body"],
                "resolved": False,
                "resolved_at": None,
                "resolved_by": None,
                "parent_id": None,
                "anchor": {
                    "from": 0,
                    "to": 0,
                    "quote": DEMO_COMMENT["quote"],
                    "prefix": "",
                    "suffix": "",
                },
            }
        ],
        settings=settings,
    )


def seed_lore(slug: str, settings: Settings | None = None) -> None:
    """Create all Cinder Crown Story Bible cards."""
    settings = settings or get_settings()
    for card in LORE_CARDS:
        create_card(slug, card, settings=settings)


def write_demo_image(root: Path) -> Path:
    """Write a small color crest PNG into ``assets/images/``."""
    from PIL import Image, ImageDraw

    dest = root / "assets" / "images" / DEMO_IMAGE_NAME
    dest.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", (480, 320), (28, 74, 92))
    draw = ImageDraw.Draw(img)
    draw.rectangle((0, 210, 480, 320), fill=(92, 64, 48))
    draw.polygon([(40, 220), (180, 70), (300, 220)], fill=(168, 42, 48))
    draw.polygon([(200, 220), (340, 48), (460, 220)], fill=(122, 28, 36))
    draw.ellipse((300, 36, 372, 108), fill=(232, 176, 48))
    draw.polygon([(210, 168), (240, 118), (270, 168), (240, 198)], fill=(236, 214, 120))
    draw.rectangle((228, 168, 252, 214), fill=(236, 214, 120))
    img.save(dest, format="PNG")
    return dest


def seed_project(
    *,
    settings: Settings | None = None,
    user_id: str | None = None,
) -> dict[str, Any]:
    """Create a full Cinder Crown project and return its config dict."""
    settings = settings or get_settings()
    actor = user_id or settings.user_name or USER_ID
    root = create_project_layout(actor, title=TITLE, settings=settings)
    slug = title_to_slug(TITLE)
    cfg = apply_project_metadata(root, owner=actor)
    write_demo_image(root)
    scene_ids = seed_manuscript(slug, root, settings, user_id=actor)
    seed_back_matter(slug, settings, user_id=actor)
    seed_comment(slug, scene_ids, settings, user_id=actor)
    seed_lore(slug, settings)
    create_format_folder(slug, "print", settings=settings)
    # Re-read so callers get ids/timestamps after seed
    cfg = json.loads((root / PROJECT_CONFIG_NAME).read_text(encoding="utf-8"))
    return cfg
