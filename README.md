# Triptych docs

The public documentation, built with [Mintlify](https://mintlify.com). Pages are `.mdx` files; `docs.json` holds the
navigation, colours and fonts.

```
npx mint dev --port 3333     # preview at http://localhost:3333 (Node 20.17+, not 25)
npx mint broken-links        # check links
npx mint validate            # check the config and pages
```

To add a page: create the `.mdx` file and list its path (no extension) under a group in `docs.json`.

Numbers and behaviour described here come from the contracts and the app. When either changes, update the page that
describes it.

## Diagrams

The animated diagrams in `images/` and the numbers in the worked examples all come from one script, which uses the
same position math the pages describe:

```
python3 scripts/visuals.py   # redraws images/*.svg and prints the example tables
```

Change the example (price, range, leverage, risk settings) at the top of the script, run it, and copy the printed
numbers into `trade/leverage-and-exposure.mdx`, `trade/health-and-liquidation.mdx` and `math/health-check.mdx`.
