# Golden set

Real receipts from one household in Spain, with a hand-checked label for each. It is the
eval set for weeks 6-7. The synthetic receipts in `synthetic.py` were too easy to tell
models apart: on seeds 1-10, every model and effort level tried matched every total and item.

| Folder | Contents |
| --- | --- |
| `images/` | Photos and app screenshots (JPEG, one PNG) |
| `pdf/` | Two PDF invoices |
| `text/` | Pasted receipt text |
| `labels/` | One JSON per case: `source`, `merchant`, `date`, `total`, `currency`, `line_items`, and `notes` on the trap the case tests |

Amounts in labels are strings, as in `Receipt`. A field left out of a label is not scored.
`category_slug` refers to Soroka's categories and is out of scope for this repo for now.

## Redaction

Personal data was removed before these files were committed:

- card numbers, payment terminal blocks and loyalty card numbers are blacked out;
- customer names, a sole trader's name and ID number, and personal phone numbers are blacked
  out; a person in the background of one photo is blurred;
- the PDFs had the same text removed from the text layer, not only covered;
- every photo had its EXIF data stripped except `Orientation`, which `publics-denia` and
  `olives-dasi` need: their pixels are stored sideways on purpose.

Labels and notes that quoted a removed value now say `XXXX` or `[redacted]`. A model
should not be scored on reading a value that is no longer in the image.
