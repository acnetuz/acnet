import { describe, expect, it } from "vitest";
import { dictionaries, LANGUAGES } from ".";

const placeholders = (text: string) => (text.match(/\{\w+\}/g) ?? []).sort();

describe("admin translations", () => {
  it.each(LANGUAGES)("%s has every key with the same placeholders", (lang) => {
    expect(Object.keys(dictionaries[lang]).sort()).toEqual(Object.keys(dictionaries.en).sort());
    for (const [key, text] of Object.entries(dictionaries.en)) {
      expect(placeholders(dictionaries[lang][key as keyof typeof dictionaries.en]), key).toEqual(placeholders(text));
    }
  });
});
