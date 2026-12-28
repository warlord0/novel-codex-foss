---
title: "Character Finder"
---

The Character Finder is an intelligent system that automatically detects character mentions in chapter text.

## How It Works

The character finder analyzes chapter content using:

1. **Pattern Matching**: Searches for character names and aliases
2. **Context Analysis**: Determines dialogue vs. narration
3. **Presence Scoring**: Calculates how prominently characters appear
4. **Classification**: Identifies featured vs. mentioned characters

Implementation in `api/routes/character_finder.py`.

## Using Character Finder

1. Write a chapter with character mentions
2. Click "Find Characters" button
3. Review detected characters with:
   - Presence scores
   - Context snippets showing mentions
   - Featured/mentioned classification
4. Select characters to link to the chapter

## Detection Features

### Name Variations

Detects all forms of a character's name:

- Primary name
- First/last name alone
- Aliases
- Titles
- Nicknames

Example:

```
Character: Elizabeth Bennett
Aliases: Lizzy, Miss Bennett, Eliza

All forms are detected in text.
```

### Context Awareness

#### Dialogue Detection

Higher weight for characters in dialogue:

```
"I need your help," Jane said.  ← High score (speaker)
"What do you need?" asked Tom.   ← High score (speaker)
Jane mentioned Sarah.            ← Lower score (just mentioned)
```

#### Action Verbs

Detects characters performing actions:

```
Jane walked into the room.       ← Action verb detected
Tom grabbed the book.            ← Action verb detected
They discussed Sarah.            ← Lower weight (passive mention)
```

### Presence Scoring

Characters receive scores based on:

- **Dialogue Weight**: 2.0 (speaking or being addressed)
- **Action Weight**: 1.0 (performing actions)
- **Mention Weight**: 0.5 (referenced in narration)

**Threshold**: Characters with score ≥ 1.5 are classified as "featured"

Configuration in `api/routes/character_finder.py` (lines 442-636).

## Results

### Featured Characters

Characters with significant presence:

- Active participants in the scene
- Speakers in dialogue
- Performing actions

### Mentioned Characters

Characters referenced but not active:

- Mentioned in passing
- Discussed by other characters
- Background references

## Configuration

### Skip Characters

Mark characters to exclude from detection:

1. Open character settings
2. Enable "Skip in Character Finder"
3. Character won't appear in future scans

Useful for:

- Common words that match names
- Background characters
- Characters you manually link

### Tuning Detection

Current settings in code:

```python
CONTEXT_SIZE = 60  # Characters around match
DIALOGUE_CONTEXT_WINDOW = 30
ACTION_CONTEXT_WINDOW = 50
FEATURED_THRESHOLD = 1.5
```

See `api/routes/character_finder.py` to adjust these values.

## Best Practices

1. **Add aliases first**: Include all name variations before running
2. **Review results**: Check context snippets for accuracy
3. **Mark false positives**: Skip characters that cause issues
4. **Run after writing**: Best to scan completed chapters
5. **Manual override**: Unlink false positives after detection

## Limitations

- **Homonyms**: Common words matching names may be detected
- **Context sensitivity**: Doesn't understand full semantic meaning
- **Language-specific**: Optimized for English dialogue patterns

## Troubleshooting

**Character not detected:**

- Add name variations to aliases
- Check spelling in text matches character name
- Verify character isn't marked "Skip in Finder"

**Too many false positives:**

- Mark character as "Skip in Finder"
- Make character name more specific
- Review and unlink false matches

**Score seems wrong:**

- Scores are relative within the chapter
- Check if character has dialogue vs. just mentions
- Review context snippets to see how detected

## API Access

Use the character finder via API:

```
POST /api/v1/character-finder/analyze-chapter
{
  "chapter_id": 123,
  "project_id": 1
}
```

See the [REST API reference](/api-reference) for the `character-finder` endpoint, or the [API overview](../architecture/api).

## Next Steps

- [Characters Guide](characters) - Character management
- [Projects Guide](projects) - Chapter organization
