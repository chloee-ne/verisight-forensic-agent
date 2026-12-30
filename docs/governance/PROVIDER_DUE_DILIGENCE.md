# VeriSight external-provider and data-processing due diligence

**Assessment date:** 2026-12-26
**Status:** provider contracts, data-processing terms and endpoint-specific retention have not been verified. Do not enable external case-data processing on the strength of this worksheet alone.

## 1. Separate the data paths

VeriSight has at least three distinct processing boundaries. They must not be treated as one provider:

| Path | Technical role | Current known configuration | Approval status |
|---|---|---|---|
| Meta Model API | Model inference and, where used, Files API uploads/deletion | Code default base URL: https://api.meta.ai/v1; key supplied locally | Legal entity, DPA, region, retention, training use and deletion scope: UNKNOWN |
| Agensi marketplace | Distribution and loading of the text-only Skill package; marketplace account and tool-call metadata | Agensi account / Creator workflow | Terms and privacy pages reviewed 2026-12-26; product suitability for confidential case data: NOT APPROVED |
| Buyer's connected agent and its model/file tools | Reads user evidence and executes the Skill workflow | Depends on each buyer's chosen agent, connectors and model provider | Provider varies by buyer; VeriSight Skill cannot control or approve this path |

A successful build or Agensi security scan says nothing about whether a buyer's underlying AI provider may process privileged/client information.

## 2. Information to request from each provider

Obtain written, dated answers from the contracting entity or an authorized privacy/security contact. Attach the actual contract, DPA, service terms, security schedule and subprocessor list; a marketing FAQ is not enough.

| ID | Required question | Minimum evidence | Status |
|---|---|---|---|
| VND-01 | What legal entity provides the service and signs the contract? | Legal name, jurisdiction, contracting document | UNKNOWN |
| VND-02 | Is the customer controller, processor, business, service provider or another role for each data path? | DPA / privacy schedule and role analysis | UNKNOWN |
| VND-03 | Which exact endpoint receives prompts, text, images, files and metadata? | Endpoint and feature inventory | UNKNOWN |
| VND-04 | Which regions process and store each data category, including support, abuse monitoring and backups? | Region schedule and subprocessor map | UNKNOWN |
| VND-05 | Is customer content used to train, fine-tune, evaluate or improve models? Is opt-out available and effective for all product tiers? | Contractual commitment and account configuration evidence | UNKNOWN |
| VND-06 | How long are prompt bodies, file uploads, extracted text, outputs, logs, safety records and backups retained? | Retention schedule by data type | UNKNOWN |
| VND-07 | What does deletion actually delete? What remains in backups, safety/abuse logs, billing or legal-hold systems? | Deletion specification and test response | UNKNOWN |
| VND-08 | Can the provider identify and delete an exact upload ID? Does this cover inference prompts that did not use Files API? | API documentation and witnessed deletion test | UNKNOWN |
| VND-09 | What security controls protect data at rest/in transit, keys, tenant isolation and privileged support access? | Security report / control description | UNKNOWN |
| VND-10 | What incident notification period applies and what information is supplied? | Contractual incident clause and response process | UNKNOWN |
| VND-11 | What subprocessors can access content, and how are changes notified? | Current subprocessor list and objection mechanism | UNKNOWN |
| VND-12 | What international-transfer mechanism and safeguards apply for each destination? | Contract, transfer assessment and relevant clauses | UNKNOWN |
| VND-13 | Can the organization audit controls or receive independent assurance reports? | SOC 2 / ISO certificate / audit rights, scope and date | UNKNOWN |
| VND-14 | Are confidential, privileged, regulated or legal-work-product data excluded or subject to special terms? | Explicit written confirmation | UNKNOWN |
| VND-15 | What happens on account termination, model change, endpoint migration or product discontinuation? | Exit / data-return / deletion clause | UNKNOWN |

## 3. Meta Model API / Files API questions

The application's deletion command can request deletion of a recorded Files API object and records a successful response for that exact ID. This does not establish deletion of inference requests, prompt bodies, logs, backups, safety/abuse records, caches, or provider-side derivatives.

Before approving any matter:
- Confirm the legal provider entity and contracting terms for the exact API account.
- Confirm whether inference endpoint and Files API have different retention policies.
- Confirm whether images sent inline are retained differently from file uploads.
- Obtain a documented retention period for prompts, output, tool logs, abuse-monitoring and backup copies.
- Run a test with synthetic content and obtain provider confirmation that the exact test file ID was deleted.
- Confirm whether non-Files-API requests can be located and deleted or expire only under a retention schedule.
- Record the limits of every deletion receipt. Never say all data erased when only a file object was deleted.

## 4. Agensi-specific findings (public materials reviewed 2026-12-26)

The current Agensi Terms of Service state that:
- Creators retain Skill ownership but grant Agensi a non-exclusive worldwide license to display, distribute and deliver the Skill through the marketplace and agent connection.
- Buyers receive a permanent, personal, non-transferable right to use an acquired Skill through their agent and may not copy, export, redistribute, resell, sublicense or share the Skill content.
- A paid listing must be submitted as a ZIP with valid Skill frontmatter, undergoes an eight-point best-effort security scan and manual review, and the creator warrants that they have all rights needed to distribute it.
- The stated revenue split is 70% of net sale price to the creator and 30% to Agensi, excluding VAT/sales tax; refunds, chargebacks or fraud can reverse creator earnings.
- Listing text may not send buyers off Agensi to a website, repository, package/download page, free/trial version or external checkout.
- Agensi's Terms require users to be at least 18 and have legal capacity to enter the contract.

Agensi's privacy documentation states:
- Agent/tool calls and some returned files/data may be processed by the provider running the tool and by the model/data provider behind it.
- Those providers may process data outside the EEA, including in the United States or Asia.
- Usage logs and agent feedback may be retained up to two years; orders and purchase IDs are retained seven years.
- Agent feedback is on by default and can be disabled in Dashboard settings.

These public statements are not a DPA or a matter-specific legal approval. Do not upload customer evidence, attorney-client communications, personal data or commercially confidential files to Agensi or to a buyer's connected external tools unless the responsible controller/client has authorized the precise data path and all contractual, legal, privacy and privilege requirements are satisfied.

## 5. Approval record

Complete one record per provider, endpoint and product tier. Do not combine separate endpoints into one approval.

| Field | Required value |
|---|---|
| Provider legal entity | [Pending] |
| Service / endpoint / account tier | [Pending] |
| Data categories | [Pending] |
| Purpose and lawful/contractual basis | [Pending] |
| Data-region list | [Pending] |
| Subprocessors reviewed on | [Pending] |
| Prompt/file/output/log retention | [Pending] |
| Training/evaluation use | [Pending] |
| Deletion scope and exceptions | [Pending] |
| DPA / contract version and date | [Pending] |
| Security assurance reviewed | [Pending] |
| Privacy/legal reviewer and date | [Pending] |
| Client/organization authorization reference | [Pending] |
| Restrictions / risk acceptance | [Pending] |
| Decision | NOT APPROVED until signed |

## 6. Operational gate

Keep EXTERNAL_DATA_PROCESSING_AUTHORIZED=off. Keep CASE_APPROVAL_REQUIRED=on. Do not create a signed case approval that purports to authorize a provider path until provider-level review, client authority and matter-specific privilege review are documented.

**Current status:** OPEN — written provider answers and organization/client authorization have not been supplied.
