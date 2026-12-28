/**
 * Character utility functions
 */

// Common titles to remove for initials
const titles = [
  "Dr.",
  "Mr.",
  "Mrs.",
  "Ms.",
  "Miss",
  "Sir",
  "Lord",
  "Lady",
  "Colonel",
  "Captain",
  "Major",
  "General",
  "Professor",
  "Prof.",
  "Rev.",
  "Father",
  "Sister",
  "Brother",
];

/**
 * Get initials from a character name
 * Handles various name formats and removes common titles
 *
 * @param name - Character name
 * @returns Two-letter initials or '??' if name is empty
 */
export function getInitials(name: string): string {
  // Check if name is in "Surname, Forename" format
  if (name.includes(",")) {
    const parts = name.split(",").map((p) => p.trim());
    if (parts.length >= 2) {
      const surname = parts[0];
      const forenames = parts[1]!.split(/\s+/).filter((p) => p.length > 0);
      if (surname && surname.length > 0 && forenames.length > 0) {
        // Remove title from forename if present
        let forename = forenames[0]!;
        for (const title of titles) {
          const regex = new RegExp(`^${title}$`, "i");
          if (regex.test(forename) && forenames.length > 1) {
            forename = forenames[1]!;
            break;
          }
        }
        return (surname[0]! + forename[0]!).toUpperCase();
      }
    }
  }

  // Remove titles from start of name
  let cleanName = name;
  for (const title of titles) {
    const regex = new RegExp(`^${title}\\s+`, "i");
    cleanName = cleanName.replace(regex, "");
  }

  // Split name into parts
  const parts = cleanName
    .trim()
    .split(/\s+/)
    .filter((p) => p.length > 0);

  if (parts.length === 0) {
    return "??";
  } else if (parts.length === 1) {
    // Single name - use first two letters
    const singleName = parts[0];
    return singleName && singleName.length > 0 ? singleName.substring(0, 2).toUpperCase() : "??";
  } else {
    // Multiple parts - surname (last), forename (first)
    const surname = parts[parts.length - 1];
    const forename = parts[0];
    return surname && forename && surname.length > 0 && forename.length > 0
      ? (surname[0]! + forename[0]!).toUpperCase()
      : "??";
  }
}
