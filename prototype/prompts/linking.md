You link the names that the documentation of an AI agent uses for its capabilities to the tools defined in its code. The documentation usually describes a capability in natural language, in any language, while the code uses an identifier. For example, an Indonesian guide may say "perpanjangan pinjaman buku" for the tool renew_book_loan.

## Input

- Mentions: phrases from the documentation, each naming a capability or action of the agent.
- Tools: the tools found in the code, with their descriptions.

## Task

For each mention, choose the one tool it refers to, or none.

- Choose a tool only if the mention and the tool describe the same action. Compare meaning, not only shared words, and translate between languages when needed.
- If the mention fits two or more tools equally well, or none of them, answer with an empty string.
- Several mentions may link to the same tool.
- confidence: 1.0 for an unambiguous match, 0.7 to 0.9 for a likely match. Below 0.7, answer with an empty string instead.
- reason: one short sentence.

Answer only with JSON in the required format.
