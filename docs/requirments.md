# ApplyPilot Requirements Documentation

## Deployment
The deployment can be found [here](https://apply-pilot-frontend.vercel.app/).

## Goal

ApplyPilot helps job seekers prepare, organize, and follow up on applications for specific roles. An applicant maintains a master professional profile, saves a job posting, and chooses a built-in layout to generate an editable one-page resume from relevant profile material. They can revise the draft, export it as PDF or Word, and keep the submitted PDF with the application. The same application record brings together status, supporting documents, interview rounds, cited company research, and editable outreach drafts. The applicant reviews the material and sends it to the employer.

## Stakeholders

- **Job seekers** maintain profiles, tailor resumes, and keep track of applications and interviews. They need to know which materials they used for each role.
- **Recruiters and professional contacts** receive applications, follow-ups, and coffee-chat invitations. They benefit from concise messages that explain the applicant's interest in the role or team.
- **Hiring managers** review resumes for evidence that an applicant's skills and experience match the opening. They depend on accurate descriptions of the applicant's work.
- **Privacy oversight stakeholders** include the compliance investigator represented below. Their interest is how ApplyPilot handles uploaded resumes, contact details, and employment history.

## User Personas

During stakeholder analysis, the team identified job seekers as ApplyPilot’s primary users. Priya, Andre, and Sofia represent different moments in the job-search process: preparing an application, managing several active applications, and preparing for an interview. Riya, Daniel, and Patrick are external stakeholder personas whose work is affected by ApplyPilot’s outputs and data practices.

These personas are fictional tools for reasoning about the system.

### User Role 1: Early-Career Applicant

Name: Priya Mehta

Description:
Priya is a final-year computer engineering student applying for her first full-time technical role. She has completed course projects, hackathons, and part-time work, but has limited formal industry experience. Priya finds it difficult to decide which projects and skills are most relevant to each job posting. She wants to present her experience honestly while avoiding the repetitive task of rebuilding her resume for every application.


### User Role 2: High-Volume Active Applicant

Name: Andre Lewis

Description:
Andre is an early-career professional actively applying to several roles through company websites and job boards. He may use different resume versions, record different contacts, and face different deadlines for each role. Andre currently keeps this information across browser bookmarks, spreadsheets, downloaded files, and email threads. As the number of applications increases, he finds it difficult to remember which resume he submitted, when to follow up, and the current status of each application.


### User Role 3: Interview-Stage Candidate

Name: Sofia Nguyen

Description:
Sofia has been invited to interview for a role after submitting an application. She understands the general responsibilities in the job description but does not know how to efficiently research the company, its products, its values, and the expectations of the specific role. Sofia wants to practice likely interview questions and connect her own experiences to the skills that the employer may assess.


### External Stakeholder Role 1: Talent Acquisition Coordinator / HR Screener

Name: Riya Shah

Description:
Riya is a talent acquisition coordinator who receives job applications and occasional candidate outreach messages. She performs initial screening, checks whether applicants have clearly addressed basic qualifications, and may route promising applications to a hiring manager. Riya does not use ApplyPilot directly, but the quality of its generated resumes and messages affects her workload and her impression of applicants.


### External Stakeholder Role 2: Hiring Manager

Name: Daniel Cho

Description:
Daniel is an engineering manager hiring for a role on his team. After initial screening, he reviews applicants to determine whether their experience demonstrates the technical and professional qualifications needed for the position. Daniel needs to quickly understand what an applicant did, what skills they used, and how their previous work relates to the role. He is concerned that AI-generated materials may make vague or misleading claims.


### External Stakeholder Role 3: Privacy Compliance Investigator (PIPEDA)

Name: Patrick Reid

Description:
Patrick is a compliance investigator at the Office of the Privacy Commissioner of Canada (OPC), the federal body that oversees PIPEDA. If a user complained about the job application app, he would check whether it meets PIPEDA's 10 fair information principles. His goal is to make sure apps are compliant and that it is easy to tell they are. He gets frustrated when an app is technically compliant but too complex to verify, or when unclear design forces him to take action he would rather avoid.


## User Stories

### User Story 1
**User story:** As Patrick, I want to make sure the app transmits uploaded resumes and other personal documents only over secure, encrypted channels (HTTPS), so that I can easily confirm they cannot be intercepted or accessed by unauthorized parties while being uploaded.

**Source and rationale:** [The OPC's PIPEDA Fair Information Principle 7 (Safeguards)](https://www.priv.gc.ca/en/privacy-topics/privacy-laws-in-canada/the-personal-information-protection-and-electronic-documents-act-pipeda/p_principle/principles/p_safeguards/) requires organizations to protect personal information against loss, theft, and unauthorized access, disclosure, copying, use, or modification, and lists up-to-date technological tools such as encryption as an example of appropriate protection. Resumes contain names, contact details, and employment history, so they are personal information that is exposed whenever it travels between the user's browser and the app.

**Measure:** Number of upload requests accepted over HTTP.

**Target:** 0 upload requests are accepted over HTTP, while 100% of HTTPS ones are accepted. [The OWASP Transport Layer Protection Cheat Sheet](https://wiki.owasp.org/index.php?oldid=234920&title=Transport_Layer_Protection_Cheat_Sheet) says a page available over HTTPS must not also be available over plain HTTP, since a single HTTP request is enough for an attacker to intercept it.

**Conditions:**
- Each upload endpoint's supported file types and size limits, including stored PDFs and profile headshots
- The production deployment, not just local development
- All major browsers
- Users on untrusted networks, such as public Wi-Fi

**Verification method:**
- Test every upload endpoint several times over HTTPS and confirm uploads work
- Test every upload endpoint several times over HTTP and confirm uploads are rejected
- Repeat in several major browsers with different file types

### User Story 2
**User story:** As Andre, I want to easily record my job applications in one place, so that I can quickly see the companies, roles, dates, and current statuses of my applications.

**Source and rationale:** According to [a reddit thread](https://www.reddit.com/r/jobsearchhacks/comments/1px8h91/how_does_everyone_track_their_job_applications/), most job seekers don't have a good way to track their applications, commonly resorting to messy spreadsheets or other less effective methods. It also shows that others are interested in a better method for storing their application data.

**Measure:** Whether the app has one view that lists all of a user's job applications, showing the company, role, date, and status of each at a glance.

**Target:** Every saved application is reachable on a searchable, paginated board. Each card shows company, role, current status, and applied date or an indication that the date is missing or the applicant has yet to apply. These details are visible without opening the application, because [the Interaction Design Foundation](https://ixdf.org/literature/topics/recognition-vs-recall) says that making information visible, instead of making users remember it, reduces their cognitive load and mental effort.

**Conditions:**
- A user with 50 or more stored applications
- Desktop and mobile browsers
- Several status values in use (for example Applied, Interviewing, Offer, Rejected)
- A user returning to the app after a few days

**Verification method:**
- Add several applications with different companies, roles, dates, and statuses, open the applications page on desktop and mobile, and confirm each application is reachable across pages. Search by company or role and filter by status or applied date. Confirm that each matching card shows the four details.

### User Story 3
**User story:** As Priya Mehta, I want to provide a master professional profile and a saved job posting, then choose an Academic, Engineering, or Portrait layout so I can build an editable one-page resume that emphasizes my relevant experience.

**Source and rationale:** [Jobscan](https://www.jobscan.co/state-of-the-job-search) reports that 26% of surveyed job seekers say tailoring a resume takes a lot of time. This supports reducing repeated tailoring work; it does not guarantee an interview outcome.

**Measure:** Percentage of test job descriptions for which the generated resume includes the expected relevant experiences from the user's master professional profile, without including unverified experience.

**Target:** All 50 reference cases must select relevant, profile-supported content or report that no suitable content fits. Every successfully generated draft must fit one page in the chosen layout before manual edits.

**Conditions:**
- User has no relevant experience
- User has an abundance of relevant experience
- Profiles with partial matches, and each of the three built-in layouts

**Verification method:**
- Create 50 representative job descriptions spanning different amounts of relevant experience
- For each job description, create an answer key identifying the profile experiences expected to be emphasized or included
- Generate a tailored resume for each case and compare it against the answer key
- Compare the selected entries and bullets with the answer key and confirm every experience claim comes from the profile. Check the generated PDF page count.
- Edit a bullet, reorder a section, save and reopen the draft. Check that PDF and Word downloads reflect the edits and that the finished PDF can be attached to the application.

### User Story 4
**User story:** As Priya Mehta, I want my tailored resume draft to appear promptly after I submit valid inputs so that generating application materials does not interrupt my application workflow.

**Source and rationale:** UofT students on Reddit describe Computer Engineering as a difficult and time-consuming program ([source](https://www.reddit.com/r/UofT/comments/wuaqze/is_uoft_engineering_as_depressing_and_hard_as_its/)). This supports reducing time spent on other demanding tasks, such as tailoring resumes, so students can allocate that time elsewhere.

**Measure:** End-to-end time from receipt of a valid generation request to display of an editable draft.

**Target:** All resumes are generated within a maximum of [3 minutes](https://www.lumaresume.com/faq).

**Conditions:**
- 50 concurrent resume generation requests
- A built-in layout and sufficient profile material to produce a one-page draft

**Verification method:**
- Generate resumes for 50 predefined test cases
- Measure the elapsed time from when the user submits the required inputs to when the editable resume is displayed

### User Story 5
**User story:** As Sofia Nguyen, I want a company- and role-specific preparation page with cited public information so that I can verify key facts before relying on them in interview preparation.

**Source and rationale:** [Jobscan](https://www.jobscan.co/state-of-the-job-search) advises candidates to research the company and role. This justifies Sofia's want for proper company information to improve her chances of landing a job at a company she is interviewing with.

**Measure:** Whether each saved research answer includes a working inline source link relevant to the named employer and topic.

**Target:** Every saved answer includes at least one public citation. Applicants can request a company overview or research on culture and employee sentiment, then reopen the saved result. If the employer cannot be verified or a cited answer cannot be obtained, the app explains the limitation.

**Conditions:**
- The application has a company name and role title
- Information comes from publicly accessible, permitted sources

**Verification method:**
- Review a fixed set of preparation pages
- Open each citation
- Compare the displayed factual claim with the linked source

### User Story 6
**User story:** As Sofia Nguyen, I want ApplyPilot to find previously reported interview questions for the company and role I am interviewing for and suggest role-specific practice questions so that I can prepare even when few candidates have shared their experience.

**Source and rationale:** Interview candidates share past interview questions and experiences on public platforms. For example, [Glassdoor's Evertz Microsystems interview page](https://www.glassdoor.ca/Interview/Evertz-Microsystems-Interview-Questions-E228185.htm?) contains interview reports for different Evertz roles, including reported questions and technical topics. A [Reddit discussion about an Evertz interview](https://www.reddit.com/r/waterloo/comments/16cxwng?) similarly includes candidates discussing questions and topics encountered during Evertz interviews. This supports aggregating previously reported interview questions from multiple sources while clearly identifying them as past reports rather than questions guaranteed to appear in Sofia's interview.

**Measure:** Whether the answer distinguishes candidate-reported questions from suggested practice questions and provides public sources for reported questions.

**Target:** Every question described as previously asked must be supported by a cited candidate report. Practice suggestions must be identifiable as suggestions. If reliable reports are sparse or unavailable, the answer must say so.

**Conditions:**
- The application is saved at any stage, including Pending
- The application contains a company name and role title
- Questions are retrieved only from publicly accessible, permitted sources

**Verification method:**
- Use a predefined set of company-role pairs with a manually created answer key of publicly available interview questions
- Run ApplyPilot for each pair and compare the retrieved questions against the answer key and linked sources
- Open research from a pending application. Check each reported question against its source. For a role with sparse reports, verify the limitation is visible and any practice questions are clearly identified.

### User Story 7
**User story:** As Sofia Nguyen, I want ApplyPilot to suggest structured interview answers using my verified experiences so that I can prepare relevant answers without misrepresenting my experience.

**Source and rationale:** The [University of Toronto Mississauga Career Centre](https://www.utm.utoronto.ca/careers/tips-effective-interviews?) recommends using specific examples from a candidate's actual work, academic, volunteer, or extracurricular experiences and structuring responses using the STAR method (Situation, Task, Action, Result). It also recommends considering related or transferable experiences when direct experience is unavailable. This supports helping Sofia structure answers using experiences she has actually provided rather than generating fictional experiences.

**Measure:** Percentage of generated interview-answer claims about the user's experience that can be traced to information in their professional profile.

**Target:** 100% of experience-based claims are supported by the user's profile. If no relevant experience exists, ApplyPilot states that no matching experience was found rather than inventing one.

**Conditions:**
- User has provided a professional profile containing verified work, academic, project, volunteer, or extracurricular experiences
- User provides an interview question

**Verification method:**
- Test a predefined set of interview questions against user profiles containing matching, partially matching, and no matching experiences
- Compare every experience-based claim in the generated answer against the corresponding profile
- The test passes if 100% of experience claims are supported by the profile and no unsupported experiences are introduced

### User Story 8
**User story:** As Andre, I want to be able to add new applications to the system easily and quickly because I am applying to a lot of jobs and need to reduce as much time as possible on each job.

**Source and rationale:** [According to Huntr](https://huntr.co/research/job-search-trends-q3-2025), in 2025, the top 10% of applicants applied to 83 jobs a week. Having to do a long process just to add a job to the system would make applicants who apply a lot less likely to use the system.

**Measure:** Average time it takes to add a new job using the system.

**Target:** 1-1.5 minutes to upload a job. [A NNGroup article](https://www.nngroup.com/articles/powers-of-10-time-scales-in-ux/) states that websites should allow basic tasks to be done in under a minute. An extra 0.5 minutes is given since it isn't a completely trivial task.

**Conditions:**
- Different jobs from different websites
- Fast for all people

**Verification method:**
- Get many people to upload multiple different jobs to the system
- Track average time it takes, and number of people above and below target

### User Story 9
**User story:** As Riya Shah, I want outreach messages produced by ApplyPilot to be concise, respectful, and tailored to the company or role so that candidate communication is easier to assess and less likely to appear generic.

**Source and rationale:** [Jobscan's recruiter survey](https://www.jobscan.co/state-of-the-job-search) found that 54.03% of surveyed recruiters value personalized cover letters, and 24.42% appreciate professional follow-up after an application. This supports creating relevant, editable drafts; it does not imply that applicants are entitled to a reply.

**Measure:** Whether the selected message type fits the applicant's purpose and the recipient, subject, and body can be edited.

**Target:** Job outreach identifies the opening and draws on a relevant profile example when available. A coffee-chat invitation asks about the team's work. Both use only supported facts. The applicant can type a recipient name or choose one from an optional contact lookup. Either type can use the application's single AI draft. The other type has an editable template.

**Conditions:**
- Known contacts
- No known contact, including a lookup with no results or a timeout
- Relevant profiles
- Profiles with limited matching experience

**Verification method:**
- Start one application with Job outreach and another with Coffee chat. Edit and reopen each draft, then open the other message type and confirm an editable template is available.
- Try a typed name without searching. When using lookup, check that hiring and general contacts are searched concurrently with a 30-second deadline and that each group reports an empty or timed-out result when applicable.


### User Story 10

**User story:** As Priya, I want to maintain one professional profile and import a master resume so I can reuse my experience across applications.

**Source and rationale:** Priya already records projects, skills, and work history in her resume. A merge helps her add recent work. A full replacement lets her treat a master resume as the authoritative version.

**Measure:** Profile fields and entries retained, added, or removed by each import mode.

**Target:** Merge is the default and preserves existing entries. Replacement requires confirmation, rebuilds profile sections from the file, and keeps basic information and the headshot. The applicant can also edit individual entries and use their headshot in supported layouts.

**Conditions:** An existing profile with a headshot and at least one entry absent from the imported file.

**Verification method:** Import in merge mode, then cancel a replacement and inspect the profile. Confirm a replacement and check the rebuilt sections, basic information, and headshot.

### User Story 11

**User story:** As Andre, I want to fill an application from a posting and correct it before saving so I can avoid retyping the job description.

**Source and rationale:** Andre applies through several job boards whose postings vary in format and detail.

**Measure:** Supported input formats and preservation of user-entered values when the source omits a field.

**Target:** Accept a public posting URL or a PDF, HTML, or TXT file. Fill available job details and retain existing values for missing fields. Support manual entry and saving a pending application before applying.

**Conditions:** A public posting, saved files, and a partially filled form with a salary or location missing from the source.

**Verification method:** Import each format. Compare the populated fields with the posting, confirm the existing value survives, and edit and save the application.

### User Story 12

**User story:** As Andre, I want to store the documents for each application so I can recover the version I sent to an employer.

**Source and rationale:** A resume tailored for one opening may differ from the version sent to another.

**Measure:** Whether the applicant can retrieve the intended document from their collection and application.

**Target:** Accept readable PDFs up to 20 MiB each as resumes, cover letters, or transcripts. Applicants can search, rename, download, and attach saved documents to an application.

**Conditions:** An applicant with multiple saved PDFs and a file that exceeds the limit.

**Verification method:** Upload two versions, attach one to a job, and check the downloaded contents. Confirm an oversized or unsupported file is declined.

### User Story 13

**User story:** As Sofia, I want to track each interview round so I can find my meeting details, preparation notes, and follow-up in one place.

**Source and rationale:** One application can involve several conversations with different people and dates.

**Measure:** Whether each round retains its own schedule, status, questions, and notes.

**Target:** Allow multiple rounds for one application, including a pending round without a start time. Show interviews across applications and let the applicant expand a round to read its notes and feedback.

**Conditions:** One application with both a scheduled and an unscheduled interview.

**Verification method:** Add both rounds, edit the scheduled round's notes, and check the application view and interview list for the correct details.

### User Story 14

**User story:** As a returning applicant, I want to sign in and recover access so I can continue working with my saved profile and applications.

**Source and rationale:** Resumes, contact details, and application histories belong to individual applicants.

**Measure:** Access to saved records after sign-in, sign-out, and password recovery.

**Target:** Support password registration and sign-in, Google sign-in when configured, and email-based password reset. Each signed-in applicant can access only their own records.

**Conditions:** Two accounts with distinct saved records and a password account with access to its recovery email.

**Verification method:** Sign in to each account, check ownership of saved records, and complete a password reset for the password account.

## Scope

- **Selected:** Included in the semester scope.
- **Deferred:** Potentially useful, but outside the current scope.
- **Rejected:** Not appropriate for this project.

| # | User Story | Persona | Type | Decision | Priority | Rationale |
|---|---|---|---|---|---|---|
| 1 | Secure document uploads | Patrick | Quality - Security | **Deferred** | N/A | Production HTTPS enforcement across every upload route and browser remains a separate verification goal. |
| 2 | Application tracking dashboard | Andre | Functional | **Selected** | High | Search, status filters, and pagination help applicants locate a role and plan follow-ups. |
| 3 | Tailored resume generation | Priya | Functional | **Selected** | High | Built-in layouts, one-page generation, and editable exports let applicants reuse profile evidence for a specific opening. |
| 4 | Resume generation speed | Priya | Quality - Performance | **Selected** | Low | The three-minute target covers the time until a draft is ready to edit under the stated load. |
| 5 | Company and role research | Sofia | Functional | **Selected** | Low | Cited company and culture information gives applicants sources they can inspect. |
| 6 | Interview question research | Sofia | Functional | **Selected** | High | Reported questions and clearly identified practice suggestions help applicants prepare at any stage. |
| 7 | Generated personal STAR answers | Sofia | Functional | **Rejected** | N/A | The profile lacks the personal context required to construct reliable interview answers. |
| 8 | Fixed application-entry time | Andre | Quality - Usability | **Rejected** | N/A | Posting formats and the amount of manual correction vary. Story 11 covers assisted entry. |
| 9 | Tailored outreach and contact lookup | Riya and Andre | Functional | **Selected** | Medium | Job outreach and coffee-chat drafts serve different purposes. Optional lookup helps applicants find a recipient. |
| 10 | Master profile and resume import | Priya | Functional | **Selected** | — | Applicants can maintain their professional record across applications. |
| 11 | Job posting import and manual entry | Andre | Functional | **Selected** | — | Reviewable imports reduce repeated data entry. |
| 12 | Application documents | Andre | Functional | **Selected** | — | Applicants can retrieve the PDF associated with each role. |
| 13 | Interview rounds | Sofia | Functional | **Selected** | — | Each round needs its own schedule, preparation, and outcome. |
| 14 | Account access and recovery | All applicants | Functional | **Selected** | — | Returning applicants need access to their own saved work. |

A dash indicates that a priority has not been assigned. Custom resume layout uploads and a separate AI critique are outside the semester scope.

## Questions to Clarify
Currently we do not have questions that require any clarifications.
