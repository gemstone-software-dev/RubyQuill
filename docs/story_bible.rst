.. _help_story_bible:

Story Bible
===========

The Story Bible lives in the inspector: cards for **Characters**,
**Locations**, and **Lore**. It is both a worldbuilding notebook and a
source of editor highlighting.

Cards
-----

Create, edit, and delete cards from the inspector. Each card has a primary
name and optional aliases. Keep aliases short and distinctive so highlights
stay useful.

Highlighting
------------

In the editor, whole-word matches of card names and aliases (including
simple possessives) are highlighted. Hover a highlight for a short summary
card.

Create from selection
---------------------

Select text in the editor, open the context menu, and choose **Create Lore
Card from Selection** to start a card from the selected phrase. You can
still edit the card fully in the inspector afterward.

Lore graph
----------

Lore cards can reference each other as a directed graph. Compile-time
context and glossary features use that graph (depth and token budgets from
project config). Cards flagged for glossaries can feed placeholders such as
character glossary expansions in export templates.

Trash and restore
-----------------

Deleted lore cards can be restored from the Story Bible trash UI when
available, similar to binder trash for manuscript items.
