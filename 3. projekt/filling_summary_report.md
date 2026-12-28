# Document Filling Audit & Verification Report

This report details the sources, substitutions, and confidence levels for all fields in the processed templates.

## ⚠️ Action Required (Unresolved & Low Confidence Matches)
| Template | Field | Location | Status/Value | Confidence |
| --- | --- | --- | --- | --- |
| template_contract.docx | `_________________` | Paragraph 2 | Project Assignment Notes
We have finalized the contract terms for the upcoming collaboration.
Compan | **Low** |
| template_contract.docx | `_________________` | Paragraph 3 | Project Assignment Notes
We have finalized the contract terms for the upcoming collaboration.
Compan | **Low** |
| template_invoice.docx | `_________________` | Paragraph 3 | Project Assignment Notes
We have finalized the contract terms for the upcoming collaboration.
Compan | **Low** |
| template_invoice.docx | `[EMPTY_CELL] context: Project Management` | Table 0 (Row 2, Col 1) | *Not filled* | **Unresolved** |
| template_invoice.docx | `[EMPTY_CELL] context: Project Management` | Table 0 (Row 2, Col 2) | *Not filled* | **Unresolved** |


## 📋 All Processed Fields
| Template | Field | Location | Substituted Value | Source | Confidence |
| --- | --- | --- | --- | --- | --- |
| template_contract.docx | `[DATE]` | Paragraph 1 | December 15, 2026 | source_notes.docx | Medium |
| template_contract.docx | `{{Company_A}}` | Paragraph 1 | Acme Corporation | source_notes.docx | High |
| template_contract.docx | `{{Company_B}}` | Paragraph 1 | Global Industries Inc | source_notes.docx | High |
| template_contract.docx | `_________________` | Paragraph 2 | Project Assignment Notes
We have finalized the contract terms for the upcoming collaboration.
Compan | source_notes.docx | Low |
| template_contract.docx | `_________________` | Paragraph 3 | Project Assignment Notes
We have finalized the contract terms for the upcoming collaboration.
Compan | source_notes.docx | Low |
| template_contract.docx | `[EFFECTIVE_DATE]` | Table 0 (Row 1, Col 1) | January 01, 2027 | source_notes.docx | High |
| template_contract.docx | `[EMPTY_CELL] context: Governing Law` | Table 0 (Row 2, Col 1) | State of New York | source_metadata.json | High |
| template_invoice.docx | `{{Invoice_Num}}` | Paragraph 1 | INV-2026-894 | source_metadata.json | High |
| template_invoice.docx | `[ISSUE_DATE]` | Paragraph 2 | December 10, 2026 | source_metadata.json | High |
| template_invoice.docx | `_________________` | Paragraph 3 | Project Assignment Notes
We have finalized the contract terms for the upcoming collaboration.
Compan | source_notes.docx | Low |
| template_invoice.docx | `{{Hours}}` | Table 0 (Row 1, Col 1) | 45 | source_metadata.json | High |
| template_invoice.docx | `[RATE]` | Table 0 (Row 1, Col 2) | $150/hr | source_metadata.json | High |
| template_invoice.docx | `[EMPTY_CELL] context: Project Management` | Table 0 (Row 2, Col 1) | *None* | None | Unresolved |
| template_invoice.docx | `[EMPTY_CELL] context: Project Management` | Table 0 (Row 2, Col 2) | *None* | None | Unresolved |