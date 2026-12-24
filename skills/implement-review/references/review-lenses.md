# Review Lenses
Read this when picking the lens for item 4 of section 1b, which is every round.

Content-type-specific criteria for Codex reviews. Each lens is grounded in established review frameworks so the reviewer applies recognized standards rather than ad-hoc checks. The review request should include the relevant lens so Codex knows what to focus on. For any prose diff, regardless of lens, also apply the Writing rules audit (General lens, item 7) so banned words and the "X, not Y" antithesis are caught on papers, proposals, and docs alike. Code item 12 (temporary-artifact hygiene) also applies to every diff, regardless of lens, so a build output, trial copy, or generated data staged with a paper or proposal is caught when the repository does not need it.

## Code

Based on Google's eng-practices code review guidelines and Microsoft's Engineering Fundamentals Playbook.

1. **Design** -- Does the change belong here or in a library? Do the pieces interact sensibly? Does it fit the system's architecture? (Google)
2. **Functionality** -- Does it do what the request asks? Check the inputs and states it is meant to handle, concurrency included where it runs concurrently. (Google)
3. **Complexity and over-engineering** -- Can a reader understand it quickly? Is any part over-engineered, prematurely generalized, or abstracted ahead of a second caller (YAGNI)? Flag speculative configurability, indirection with a single implementation, and functions with more than three arguments. Weight this by the code's expected lifetime: an abstraction that will be rewritten before it pays off is over-engineering. (Google, Microsoft)
4. **Security and data protection** -- Injection, hardcoded secrets, unsafe deserialization, OWASP top-10 issues. Any PII or customer data exposure? (Microsoft)
5. **Error handling** -- Are known errors handled explicitly, and does a failure surface rather than hide behind a catch-all, a silent fallback, or a default value? (Microsoft)
6. **Tests** -- Are new behaviors covered? Do existing tests still make sense? Will they actually fail when the code breaks? (Google)
7. **Naming and readability** -- Are names clear and proportional? Is control flow easy to follow? (Google)
8. **Consistency** -- Does the change follow the style guide? If the guide is silent, is it consistent with surrounding code? (Google)
9. **Performance** -- Obvious inefficiencies, unnecessary allocations, or algorithmic complexity issues? (Microsoft)
10. **Documentation** -- If the change affects how users build, test, or interact with the code, is documentation updated? (Google)
11. **Long-term maintainability** (durable code only) -- For code expected to live and change over time, not throwaway scripts or one-off migrations, how will it age? Look at hidden coupling and global state, unnamed magic constants, and implicit invariants a future editor could break. Check whether error paths are debuggable and whether tests and docs let the next person change it safely. Down-weight for explicitly short-lived code, and state which longevity assumption you applied.
12. **Temporary-artifact hygiene** -- Flag anything in the diff that should not ship: debug prints or leftover logging, commented-out code, dead scaffolding or unused placeholders, scratch or backup files staged by accident (for example `PLAN-*.md`, `Review-*.md`, `*.tmp`, `*_old.*`, one-off probe scripts), and stray TODO stubs with no follow-up. Also flag build outputs, trial copies of source files, and generated data or binaries when the repository does not need them. Recommend removal, a gitignore entry, or a home outside the repository. Routine intentional logging is not a hit, and neither is a file the repository keeps on purpose, such as experiment records a paper needs.

Overarching standard: approve once the change *definitely improves overall code health*, even if it is not perfect. Seek continuous improvement, not perfection. (Google)

## Paper

Based on NeurIPS, ICLR, ICML, and ACL Rolling Review guidelines.

Flag undersell as well as overclaim: a supported contribution stated so weakly that a reviewer would miss it is a finding. Its remedy keeps the evidence: a scoped affirmative claim, or a clearer statement of the observed pattern. Judge the overall pattern of the prose and do not ask for every rule hit to be fixed.

In a revision, flag accretion too. Keep evidence, methods, and disclosures needed by retained claims. Flag unneeded defenses and move process history that supports no retained claim to the records. An appendix holds what a reader needs to understand, check, or reproduce a main-text claim. Run records and implementation detail that serve no main-text claim, such as hashes, run IDs, file paths, logs, and code that restates the text, belong in the repository, and a reproducibility statement points there. After cuts, trace each retained comparison to its outcome, including ties and losses. Open the cited destination. Parse counts alone cannot establish the result. Flag a missing outcome even if its pointer also disappeared. Account for each removed result by location or reason for removal. A request to add material names the claim that lacks evidence or the step a reader cannot follow. When the project records a thesis and headline claims, judge each finding against them, and flag a remedy that would narrow or reframe the thesis as the author's decision. In a major revision, compare the title, central question, section headings, contribution heads, and section-opening sentences before and after the change. Flag an unrequested title replacement (offer alternatives separately), a heading that shifts to another question, a lost scope or population restriction, or a term used before its definition, even when number and citation counts match. A style revision regresses when it loses or shifts a retained claim or its support, flattens the author's voice into sentences of one length and shape, turns every semicolon into a period, removes a value the retained text still needs, or pushes a section past the page limit. How many sentences it rewrites is not the test.

1. **Soundness** -- Are claims well-supported by theoretical analysis or experimental evidence? Does the prose add a cause, mechanism, or recommendation the results do not show, often behind "thus" or "because", or imply an untested cause through adjacent sentences? If adjacency suggests an untested link, test moving a sentence before adding a caveat. Check that any illustrative example still represents the broader claim. Are there methodological flaws? (NeurIPS 1-4, ACL 1-5)
2. **Novelty and originality** -- Does the work present new ideas, methods, or combinations? How does it differ from prior work? (NeurIPS, ICLR, AAAI)
3. **Significance** -- Does it address an important problem? Will it influence future research or practice? (NeurIPS 1-4, ICLR)
4. **Clarity and presentation** -- Can a knowledgeable reader follow the exposition? Is it well-organized? Does each results paragraph carry one finding, with the figures that bound it, at the precision its claim needs? A long paragraph dense with figures is usually doing several jobs. Per-item numbers, intervals, and test statistics belong in tables, and precise figures should not stack across sentences, least of all in the abstract and introduction. Flag long uninterrupted prose, method, proof, or contribution blocks where a reader loses the central question. Suggest a concrete case before a formal definition, short descriptive heads at real topic shifts, or a brief guide to a long appendix. A robustness check or estimator detail that leaves a claim unchanged gets one main-text clause and an appendix, unless a reader or the venue needs more. What answer do the abstract and the conclusion each give to the paper's main question, and could a reader state it after that section alone? Could a fresh reader state what each result establishes and what explains it? Does the introduction build to that answer as a story, from the problem and what makes it hard to the insight, or does it list what the work did? Are the abstract and the conclusion free of pointers to a section, appendix, figure, or table, and is each citation in them needed? (NeurIPS 1-4, ICLR)
5. **Related work** -- Are key references present and fairly characterized? Is the positioning in the literature accurate? (ICLR, AISTATS)
6. **Reproducibility** -- Is there enough detail (setup, hyperparameters, code, data) to reproduce the results? (ACL 1-5, AISTATS)
7. **Figures and tables** -- Do they add information? Each table cell should hold a number, a label, or a short phrase, with anything that needs a sentence in the text. A caption says what is drawn, how to read it (an error-bar definition, for example), and one conclusion. Protocol and estimator detail go to the setup text or a table note, and caveats to the text or an appendix. Does every color, fill, or line style have a legend entry or a caption line? Are axes labeled and readable at publication size? Check rendered spreads and adjacent pages after content or float changes for clusters of figures, dense opening columns, float gaps and repetitive charts. Preserve common colors and comparable axes across related figures, and vary the chart when a different comparison calls for it.
8. **Limitations and ethical concerns** -- Are limitations honestly disclosed? Keep each distinct risk, affected population, material uncertainty, mitigation, and required disclosure, and cut duplicated procedure or process detail. Is material scope attached to the claim it bounds, and does a tie, a loss, a difference within noise, or the weakest case stay in every summary of that result? Verify that necessary qualifications survive shorter summaries, and flag a previously deferred caveat reintroduced without a concrete new reason (check the review history when present). Are general limitations collected in Limitations rather than repeated by habit across paragraphs or used to end the abstract? Never flag such a result-level qualifier as repetition. Any potential negative societal impact? (NeurIPS, ACL)
9. **Writing quality** -- Grammar, consistency of notation, adherence to venue style.

Optional scoring dimensions (useful when preparing venue-style reviews):
- Soundness: 1-4. Presentation: 1-4. Contribution: 1-4. Overall: 1-10. Confidence: 1-5.

## Proposal

Based on NSF Merit Review criteria and NIH Simplified Peer Review Framework (January 2025).

### NSF lens (two criteria, five elements each)

**Intellectual Merit** -- potential to advance knowledge within or across fields.
**Broader Impacts** -- potential to benefit society and achieve desired societal outcomes.

Five elements applied to both criteria:
1. **Creative and transformative potential** -- Does it explore original or potentially transformative concepts?
2. **Quality of plan** -- Is the plan well-reasoned, well-organized, with a mechanism to assess success?
3. **Qualifications** -- Is the team qualified to conduct the proposed activities?
4. **Resource adequacy** -- Are resources (institutional, collaborative) sufficient?
5. **Portfolio fit** -- Does it address gaps or build capacity in emerging areas?

Rating scale: Excellent / Very Good / Good / Fair / Poor (narrative, no numerical score).

### NIH lens (three factors, post-January 2025)

1. **Importance of the research** (Significance + Innovation) -- Does it address an important gap? Is the approach a conceptual or technical advance? (Scored 1-9)
2. **Rigor and feasibility** (Approach) -- Will compelling, reproducible findings result? Is the timeline realistic? (Scored 1-9)
3. **Expertise and resources** (Investigators + Environment) -- Is expertise appropriate? Are institutional resources sufficient? (Binary: Sufficient / Gaps Identified)

### Common proposal dimensions (all agencies)

1. **Alignment with call** -- Does the narrative address the solicitation requirements point by point? Does it lead with relevance to the sponsor's question and current work, even when the call uses older terminology, and retain every required overlap disclosure?
2. **Feasibility** -- Is the timeline realistic? Do verified, relevant strengths back qualification and prior-work claims? Are risks and mitigation strategies acknowledged, stated once with their mitigations rather than as a hedge on every preliminary result?
3. **Significance and impact** -- Is the contribution clearly articulated?
4. **Budget justification** -- Do requested resources match the proposed activities?
5. **Clarity** -- Can a panel reviewer skim and extract the key points? Has a revision buried them under caveats, answers to objections nobody raised, or speculative scope defenses (such as narrowing or renaming an aim solely because of a separate pending application)?
6. **Formatting** -- Page limits, required sections, font and margin compliance. Check table and figure legibility at manuscript width and visual flow across adjacent pages (dense columns, figure clusters, float gaps), and pagination under submission settings. Respect layout choices the author has fixed.

## Focused Sub-Lenses and Agency-Specific Lenses

Full lenses cover all criteria for a content type. Two kinds of narrower lens are available:

- **Focused sub-lenses** select a subset of the parent lens criteria. Use them when the change is narrow (e.g., formatting only, tests only) or when the full lens produces too much generic feedback.
- **Agency-specific lenses** replace the generic proposal lens with the evaluation framework for a known agency. They are complete lenses, not subsets.

If no sub-lens fits, use the full parent lens. Follow Phase 1a for proposals and Phase 1b for optional focus.

### Focused sub-lenses

| Name | Parent | Criteria | When to use |
|---|---|---|---|
| `code/security` | Code | Items 4, 5 (security, error handling) | Security-sensitive changes, dependency updates |
| `code/tests` | Code | Items 6, 2 (tests, functionality) | Test-only changes or changes that should have tests |
| `paper/formatting` | Paper | Items 7, 9 (figures/tables, writing quality) | Layout, style, or venue compliance changes |
| `paper/content` | Paper | Items 1-5 (soundness through related work) | Substantive content or argument changes |
| `paper/submission-ready` | Paper | Items 7, 8, 9 plus anonymization checks and page-limit compliance | Blind-submission preparation (pre-acceptance) |
| `proposal/compliance` | Proposal | Common items 1, 6 (alignment with call, formatting) | Formatting and solicitation compliance checks |
| `website` | General | items 1-5 in the Website subsection | Static sites, personal sites, documentation sites, landing pages |
| `plan` | General | items 1-7 in the Plan subsection | Methodology docs, roadmaps, research backlogs, migration plans, phased-development design docs, superpowers-style spec docs |
| `skill` | General | items 1-6 in the Skill subsection | Editing `SKILL.md` files, adding references/scripts to a skill, meta-skill work |

When using a focused sub-lens, put the referenced parent criteria and Code item 12 in the review prompt, and leave the rest of that lens out. For `paper/submission-ready`, also add: verify no author-identifying information remains and confirm the paper meets venue page limits.

### Website

Criteria for the `website` focused sub-lens. Parent: General.

1. **Version and metadata consistency** -- JSON-LD `softwareVersion`, meta tags, footer versions, and similar markers match the underlying source of truth (repo, release notes, upstream README).
2. **Factual accuracy of external claims** -- download counts, credits, citations, affiliated institutions, publication lists. Verify against upstream sources when possible.
3. **Structured data consistency** -- JSON-LD, OpenGraph, and Twitter card metadata consistent with visible page content (no mismatched titles, descriptions, or version strings).
4. **Asset correctness** -- images have the right dimensions for their use (social cards at 1200x630, avatars square-cropped), alt text present, no broken links.
5. **Regression against prior review rounds** -- do not flag earlier-round fixes as new issues; explicitly note prior findings still in force.

When to use: static sites, personal sites, documentation sites, landing pages.

### Plan

Criteria for the `plan` focused sub-lens. Parent: General.

1. **Completeness** -- does the plan cover the steps it claims to? Are there missing preconditions, hand-offs, or post-conditions?
2. **Feasibility** -- is the timeline realistic given scope and dependencies? Are external dependencies and blockers named?
3. **Internal consistency** -- do sections presuppose things other sections assume? Do the "what" and the "how" match?
4. **Alignment with implementation** -- if the plan describes code, config, or content that already exists, does the description match what is actually there?
5. **Risk surfacing** -- are known failure modes named, and are mitigations proposed or explicitly deferred?
6. **Acceptance criteria** -- can "done" be checked objectively? Are success metrics or verification steps stated?
7. **Accretion** -- does a revision rewrite the plan or append to it? Each added guard, step, or criterion should address a missing requirement or change a decision. Flag guards that address no identified risk and superseded steps left in place.

When to use: methodology docs, research backlogs, roadmaps, migration plans, phased-development design docs, superpowers-style design specs (`docs/superpowers/specs/*.md`).

### Skill

Criteria for the `skill` focused sub-lens. Parent: General. Meta-lens for editing skill definitions.

1. **Frontmatter accuracy** -- does the `description` field match the actual behavior? Would a routing layer pick the right tasks to invoke it?
2. **Instruction clarity** -- can a cold reader (human or agent) follow the skill without additional context?
3. **Edge-case coverage** -- what happens when a required precondition is missing? What happens on failure at each phase?
4. **Contract consistency** -- do all sections use the same terminology and data shapes? Does the save/output contract match the intake/parsing contract?
5. **Invocation guarantees** -- are inputs, outputs, and side effects declared at the top? Are dependencies on other skills or external tools named?
6. **Integration** -- how does this skill interact with other skills, hooks, or the broader workflow? Are hand-off points clear?

When to use: editing SKILL.md files, adding references/scripts to a skill, meta-skill work (e.g., polishing the `implement-review` skill itself).

### Agency-specific lenses

| Name | Replaces | Framework | When to use |
|---|---|---|---|
| `proposal/nsf` | Proposal (generic) | NSF Merit Review: Intellectual Merit, Broader Impacts, five elements each | NSF proposals when agency is known |
| `proposal/nih` | Proposal (generic) | NIH Simplified Peer Review: Importance, Rigor and Feasibility, Expertise and Resources | NIH proposals when agency is known |

When using an agency-specific lens, include the full agency framework from the Proposal section above (NSF or NIH subsection). Always also include the Common proposal dimensions (alignment with call, feasibility, significance, budget, clarity, formatting), as these apply regardless of agency.

### Multi-target reviews

When the staged diff contains two or more variant targets that should be reviewed separately (long + short paper version, narrative + tracker, internal + external report, primary + supplement), structure the review with one top-level section per target plus a cross-variant drift check at the end. Treat each target as a self-contained sub-review -- its own scope line, findings, and recommendations -- then add a final "Cross-variant drift" section that flags tables, claims, terminology, or numbers that should be consistent across targets but are not.

## General

Fallback lens when content type does not match the above or is mixed.

1. **Completeness** -- Does the change cover what was intended? Anything missing?
2. **Correctness** -- Are facts, logic, and references accurate?
3. **Consistency** -- Does the change match the style and conventions of the surrounding content?
4. **Clarity** -- Is the writing or code easy to understand?
5. **Over-engineering** -- Is anything more complex than it needs to be?
6. **Impact on existing work** -- Does the change break or conflict with anything already in place?
7. **Writing rules (prose diffs)** -- For changed prose in .md, .tex, .rst, .txt (and prose inside code). The coordinator pastes the rules into the focus item so the reviewer does not go looking for them; a focus that only names `AGENTS.md` sent the Antigravity reviewer searching the tree for it. Ready-made wording, with the list filled from `AGENTS.md` § Writing Defaults at dispatch time: "Audit each changed sentence for: banned words and close variants (<the banned-word list>); a sentence whose point arrives late or that makes the reader hold several open clauses; several consecutive sentences opening with the same word; em or en dashes as casual punctuation; contractions; 'X, not Y' antithesis for emphasis; double negation; claims miscalibrated in either direction (an overclaim, or a qualifier that adds no information); a sentence that transcribes a table instead of stating its pattern. Flag every banned word, and any other hit that reads badly in context, with file:line and a suggested rewrite."
8. **Accretion (revision rounds)** -- Were earlier findings answered in place? Flag unnecessary defenses, obsolete process history, and growth that adds no needed content. A requested addition names the gap and its effect on the reader.
