# Triptych docs: instructions for agents

- This is Triptych's public documentation, built on [Mintlify](https://mintlify.com). Pages are MDX with YAML frontmatter; `docs.json` holds navigation, colours and fonts.
- If you can run shell commands, run `npx mint@latest instructions` before a Mintlify task: it prints current guidance for the CLI.
- Diagrams (`images/*.svg`) and the numbers in the worked examples come from `scripts/visuals.py`. Change the script and rerun it; never edit an SVG or an example number by hand.
- Never push without being asked: a push to `main` publishes the site.

## Source of truth

Everything stated here must match the contracts and the app. Don't state a number, limit or behaviour you haven't checked in them. When the product changes, update the page that describes it.

## Style

- Plain words, short sentences, second person ("you"), active voice.
- Explain simply, without talking down to the reader. Use the fewest words that keep the meaning: cut any word, sentence or section the reader would not miss.
- Keep every section short and to the point. The model for length, directness and wording is Hyperliquid's docs (https://hyperliquid.gitbook.io/hyperliquid-docs): read a few of its pages before rewording ours, and write in the same register (plain, factual statements; no selling, no filler). Take the style, not the sentences: never copy its text, and never mention it in a page.
- Sentence case for headings. Bold for things the reader selects in the app: **Settings**.
- Explain a term the first time it appears on a page. There is no glossary.
- Illustrative numbers are labelled as examples. Rates and APRs are never promises.
- Don't name or compare with other protocols' products.
- In prose, write amounts as "1,000 USDG", not with a dollar sign: two dollar signs on a line are read as math.
- Avoid a bare `<` or `{` in prose: MDX reads them as code.

## Adding a page

Create the `.mdx` file and add its path, without the extension, to a group in `docs.json`. Then run `npx mint validate` and `npx mint broken-links`.
