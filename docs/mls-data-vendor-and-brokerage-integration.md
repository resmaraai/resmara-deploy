# MLS data: becoming a licensed vendor and integrating brokerage feeds

Internal working note. US MLS listing data. Not legal advice; every licence is negotiated per MLS and per brokerage.

## 1. What the data licence is

An MLS owns the compilation of its members' listings and licenses it out. The licensor is the MLS or its platform: Trestle states "the MLO is the copyright holder and data licensor" and only facilitates the agreement ([Trestle FAQ](https://trestle-documentation.corelogic.com/support/faq/)). Separately, the listing broker "should own, or have the authority to license all listing content (e.g., photographs, images, graphics…)" before submitting to the MLS ([NAR Handbook 2025, §E-15](https://www.nar.realtor/sites/default/files/2025-01/PDF-HMLP-2025-Handbook-on-Multiple-Listing-Policy-2025-01-16.pdf)).

The signature chain is three-party in substance: the **broker sponsors the vendor** (MLSs license vendors who serve their members), the **vendor signs the MLS licence**, the **MLS approves the product and URL**. OneKey states "data licensing is managed by the broker," and its process has the vendor add the broker to a subscription, the broker sign, then OneKey review the website and signature ([OneKey](https://support.onekeymls.com/hc/en-us/articles/27251536794644-Data-Delivery-Resources)). Trestle notes MLSs "typically require a real estate broker or agent to ratify the contract or require the technology provider to submit a periodic report that shows which members are using its service" ([Trestle](https://trestle-documentation.corelogic.com/support/faq/)). Some MLSs put all three signatures on one document ([GFLR IDX licence](https://www.dakno.com/site_data/dakno/editor_assets/IDX-Agreements/ragfl.pdf)).

**Why agent logins are not the route.** Credentials are personal and non-transferable. MetroList forbids disclosing a password to "any vendor or other party purporting to provide any product or service related to the MetroList MLS," with an automatic $250 fine ([MetroList Rules §12.20](https://prospector.metrolist.net/documents/mls_rules/MLS_Rules.pdf)). MLS Now states listing content "may not be transferred to any third party (including software vendors or online AI tools) without a separate license agreement" ([MLS Now Rules](https://mlsnow.com/wp-content/uploads/2026/11/MLSN-Rules-Regs-11-16-2026.pdf)).

## 2. The routes to licensed data

- **RESO Web API** — current transport; the legacy RETS feed is deprecated by RESO, which does not supply data — credentials come from the MLS after you accept its licence ([RESO](https://www.reso.org/reso-web-api/)). Association MLSs must implement RESO standards ([Handbook §B-12](https://www.nar.realtor/sites/default/files/2025-01/PDF-HMLP-2025-Handbook-on-Multiple-Listing-Policy-2025-01-16.pdf)).
- **RESO Common Format** — API-agnostic JSON; certification is free for members, ~1 week once queued, and expires with the Data Dictionary version ([RESO RCF](https://www.reso.org/reso-common-format/)). A payload standard, not a licence.
- **IDX** — display of other participants' listings on an approved public site. Display only: participants may not use IDX listings "for any purpose other than display," may not distribute any portion of the database, must refresh at least every 12 hours, may not modify other participants' listings, and may not display expired or withdrawn listings ([Handbook §§18.2.2, 18.2.6, 18.2.5, 18.2.11, 18.3.12](https://www.nar.realtor/sites/default/files/2025-01/PDF-HMLP-2025-Handbook-on-Multiple-Listing-Policy-2025-01-16.pdf)).
- **VOW** — behind a login, only after a lawful broker-consumer relationship ([Handbook, VOW policy](https://www.nar.realtor/sites/default/files/2025-01/PDF-HMLP-2025-Handbook-on-Multiple-Listing-Policy-2025-01-16.pdf)).
- **Broker back-office (BBO)** — on request the MLS must give a participant's designee the single feed; BBO covers all listings plus roster with no listing-level opt-out, for brokerage management, CRM, productivity reports and market stats ([Handbook §E-20](https://www.nar.realtor/sites/default/files/2025-01/PDF-HMLP-2025-Handbook-on-Multiple-Listing-Policy-2025-01-16.pdf)).
- **Own-listing use** — "Participant Listings Use": the participant's own listings "in any manner Participant deems appropriate, including… public display" ([MLS Grid Agreement §I](https://cdn.prod.website-files.com/6af63af5bf7db619fd0c63e9/6af74f9ed2234af92cb51055_MLS%20GRID%20Data%20License%20Agreement.pdf)).

**Which route fits automated campaigns.** Not IDX. Emailing or texting listing content to consumers is distribution beyond display and outside the approved URL, which §18.2.2 and §18.2.6 forbid. The defensible route is a **per-brokerage own-listing feed** (Participant Listings Use, or BBO delivered to the brokerage's designee). Two conditions: name campaign generation as a permitted use, since BBO's list does not expressly include outbound marketing (MLS Grid permits an "other use… explicitly approved by the applicable MLS" addendum); and assume no rights over *other* brokers' listings for "just sold nearby" creative. CRM terms also bar unsolicited communication using MLS data ([MLS Grid §I](https://cdn.prod.website-files.com/6af63af5bf7db619fd0c63e9/6af74f9ed2234af92cb51055_MLS%20GRID%20Data%20License%20Agreement.pdf)); campaigns go to each brokerage's own clients.

## 3. Cost and timeline

| Item | Published figure | Source |
|---|---|---|
| OneKey (NY) vendor feed | $250/month + $20/month per licence | [OneKey](https://support.onekeymls.com/hc/en-us/articles/27251536794644-Data-Delivery-Resources) |
| MIAMI, Trestle vendor feed | $85/month per feed | [MIAMI](https://www.miamirealtors.com/mls/webapi/pricing/) |
| MIAMI, Vendor IDX Plus | $1,310/year (1–10 clients) to $102,375 (3,001–9,999) | [MIAMI](https://www.miamirealtors.com/mls/webapi/pricing/) |
| MIAMI, Vendor VOW/back office | from $1,703/year | [MIAMI](https://www.miamirealtors.com/mls/webapi/pricing/) |
| Broker's own IDX/back-office feed | free at MIAMI, one feed | [MIAMI](https://www.miamirealtors.com/mls/webapi/pricing/) |
| FMLS vendor application | $250 one-time | [FMLS](https://www.fmls.com/marketplace-info) |
| Bright MLS | not published; ask Bright content licensing | [Bright](https://brightmls.com/directdataaccess) |

At volume the annual client-tier line is the real number.

Timelines: Bright publishes **2–4 weeks** from a complete application, with 30 days to sign and 30 days to pay once issued ([Bright](https://brightmls.com/directdataaccess)); FMLS quotes **2 business days** for product review ([FMLS](https://www.fmls.com/marketplace-info)); NAR requires IDX feed requests be acted on within **5 business days** or an estimated decision date issued ([Handbook, IDX policy](https://www.nar.realtor/sites/default/files/2025-01/PDF-HMLP-2025-Handbook-on-Multiple-Listing-Policy-2025-01-16.pdf)). OneKey and MIAMI publish no turnaround — not published; ask OneKey (IDX@OneKeyMLS.com) and MIAMI's data team. Plan 3–8 weeks per MLS.

## 4. Vendor application, in order

1. **Incorporate and name a signatory.** Platforms ask for legal name, state of incorporation and the person authorised to execute licences ([Trestle for Technology Providers](https://trestle.corelogic.com/Content/Trestle%20for%20Technology%20Providers%20Release%20v3.pdf)).
2. **Register as a data consumer** on the MLS's platform — MLS Grid, Trestle or Bridge ([OneKey step 1](https://support.onekeymls.com/hc/en-us/articles/27251536794644-Data-Delivery-Resources); [Bridge](https://bridgedataoutput.com/docs)).
3. **Create one product record per product.** MLSs "typically require a separate data license for each product" ([Trestle](https://trestle.corelogic.com/Content/Trestle%20for%20Technology%20Providers%20Release%20v3.pdf)); FMLS approves products individually ([FMLS](https://www.fmls.com/marketplace-info)).
4. **Submit the use description with production and staging URLs** ([OneKey step 3](https://support.onekeymls.com/hc/en-us/articles/27251536794644-Data-Delivery-Resources)).
5. **Produce the pack:** security policy (firewalls, access control, encryption, 24-hour breach notice), data-retention and deletion policy, DMCA agent and copyright notice, and where required technology/professional liability with cyber cover — Houston's three-way agreement clause 23 ([HAR](https://www.harconnect.com/wp-content/uploads/2024/10/3-Way-Third-Party-Services-Agreement-2022c-1.pdf)). Bright runs a manual licensing, compliance and security review ([Bright](https://brightmls.com/directdataaccess)). RESO certification is not an entry ticket but signals maturity. SOC 2 is a brokerage-procurement ask, not an MLS clause; do not commission an audit pre-emptively.
6. **Disclose subcontractors and AI.** MLS Grid requires prior written approval to subcontract and has an AI Use Addendum ([MLS Grid §§V(f)(xi), V(g)](https://cdn.prod.website-files.com/6af63af5bf7db619fd0c63e9/6af74f9ed2234af92cb51055_MLS%20GRID%20Data%20License%20Agreement.pdf)); Bright does not license data for AI assistants or model training at all ([Bright](https://brightmls.com/directdataaccess)). Any LLM in the copy pipeline is a declared subprocessor.
7. **Broker-side authorisation, per brokerage:** broker signs the licence request (agent first, then broker where an agent is named), supplies MLS ID and office MLS ID, and the MLS reviews the site before credentials issue ([OneKey steps 3–7](https://support.onekeymls.com/hc/en-us/articles/27251536794644-Data-Delivery-Resources)). Bright requires Broker of Record approval because data is controlled at brokerage level ([Bright](https://brightmls.com/directdataaccess)).

## 5. Onboarding one brokerage

Ask for: legal brokerage name and MLS/office ID; office and agent roster; entitlement (own listings vs MLS-wide); approved production and staging URLs; branding rules (brokerage name visible, licence number where state law requires); a photo-rights attestation; a compliance contact; written acknowledgement of reporting and audit. MLSs commonly require a periodic list of customers and URLs ([GFLR §11](https://www.dakno.com/site_data/dakno/editor_assets/IDX-Agreements/ragfl.pdf)).

Mapping: key on the listing identifier; gate on status so a campaign stops when a listing goes pending, closed or withdrawn — outdated data may not be used and expired/withdrawn display is prohibited ([MLS Grid §V(f)(iv)](https://cdn.prod.website-files.com/6af63af5bf7db619fd0c63e9/6af74f9ed2234af92cb51055_MLS%20GRID%20Data%20License%20Agreement.pdf), [Handbook §18.3.12](https://www.nar.realtor/sites/default/files/2025-01/PDF-HMLP-2025-Handbook-on-Multiple-Listing-Policy-2025-01-16.pdf)); flag media rights per photo; render the listing firm and the listing participant's phone or email on every asset ([Handbook §18.2.12](https://www.nar.realtor/sites/default/files/2025-01/PDF-HMLP-2025-Handbook-on-Multiple-Listing-Policy-2025-01-16.pdf)).

Encode, don't document: attribution on every creative; no redistribution; photographs belong to the listing broker or its licensor — no reuse outside that brokerage's listings; advertising and co-branding on IDX pages is restricted, outright prohibited at some MLSs ([Handbook §18.3.16](https://www.nar.realtor/sites/default/files/2025-01/PDF-HMLP-2025-Handbook-on-Multiple-Listing-Policy-2025-01-16.pdf)); audit rights include full system access ([MLS Grid §VIII](https://cdn.prod.website-files.com/6af63af5bf7db619fd0c63e9/6af74f9ed2234af92cb51055_MLS%20GRID%20Data%20License%20Agreement.pdf)).

## 6. Risks and the first 90 days

- **No sponsor, no deal.** Trestle calls it "very unlikely" an MLS licenses a vendor that does not serve its members ([Trestle](https://trestle-documentation.corelogic.com/support/faq/)).
- **Use-case mismatch** is the usual denial: marketing other brokers' listings from an IDX feed is outside the grant.
- **Product sprawl.** Each new product or URL needs approval; a second surface on an approved token is a breach.
- **AI handling** — undisclosed LLM use, or AI features at a prohibiting MLS, ends the relationship quickly.
- **Status lag.** A campaign still running after a price change or withdrawal is a visible, fineable violation.
- **A brokerage's existing feed does not extend to us.** We still need broker ratification and our own product licence, plus written approval from the incumbent vendor and the MLS to pass data to us.
- **Breach notification** within 24 hours ([MLS Grid §V(a)](https://cdn.prod.website-files.com/6af63af5bf7db619fd0c63e9/6af74f9ed2234af92cb51055_MLS%20GRID%20Data%20License%20Agreement.pdf)).

**90 days.** Weeks 1–2: pick two MLSs with one design-partner brokerage each (OneKey and MIAMI are the priced, documented ones); draft the permitted-use paragraph and confirm it with each MLS first. Weeks 3–4: security and retention policies, DMCA agent, subcontractor list. Weeks 5–6: file vendor applications; broker signs. Weeks 7–9: build against the staging URL the MLS reviews — status gating and attribution first. Weeks 10–12: site review, credentials, first live brokerage. Do not commit to a dashboard date before the first licence is signed: it does not exist yet, and MLS integration is not in the current build.
