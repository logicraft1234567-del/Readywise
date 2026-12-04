"""Everything that differs between interview types: the questions we ask, how we research, what the briefing contains,
how the interviewers behave, what is scored, and the look of the research animation."""

OPP, YOU, INT = "The opportunity", "Your story", "The interview"

def F(key, short, label, kind="text", ph="", opts="", sec=YOU, req=False):
    """short = the name stored with the answer (shown as a chip and sent to the AI). ph = placeholder example."""
    return {"key": key, "short": short, "label": label, "type": kind, "ph": ph, "options": opts.split("|") if opts else [], "sec": sec, "req": req}

def S(key, title, icon, ask): return {"key": key, "title": title, "icon": icon, "ask": ask}
def P(label, ask): return {"label": label, "ask": ask}

JOB_KINDS = ("startup", "employment", "internship", "graduate")   # the job-type interviews: the research decides whether the panel sets a hands-on task

WORRY = F("worry", "Biggest worry", "What worries you most about this interview?", "textarea", "e.g. I freeze on technical questions, or I never know how to answer 'tell me about yourself'", sec=INT)

PROFILES = {
 "startup": dict(label="Startup job", icon="rocket", blurb="Fast-moving teams, founders, broad ownership", company_label="Startup name", position_label="Role you are applying for",
   doc_label="Job post or startup one-pager", duration=30, format="Founder conversation + technical + culture", base="advanced", panel=["Tom", "Alex", "Sarah"],
   fields=[F("what", "What they do", "What does the startup do, in your own words?", "text", "e.g. Payments API that lets African fintechs accept cards", sec=OPP, req=True),
           F("stage", "Funding stage", "Funding stage", "select", opts="Pre-seed|Seed|Series A|Series B or later|Bootstrapped or profitable|Not sure", sec=OPP),
           F("team", "Team and manager", "Team size and who you would report to", "text", "e.g. 12 people, reporting to the CTO", sec=OPP),
           F("stack", "Stack and skills", "Tech stack or skills the post asks for", "text", "e.g. Python, Postgres, AWS, React", sec=OPP),
           F("why", "Why this startup", "Why this startup, and why now? Be honest.", "textarea", "What pulled you to them instead of a safer company?"),
           F("built", "Built end to end", "Something you built or shipped end to end that you will talk about", "textarea", "What was it, how many users or what result, what went wrong?"),
           F("rounds", "Rounds", "What do you expect the process to include?", "select", opts="Founder chat|Take-home task|Live coding or pairing|Several rounds with the team|Not sure", sec=INT), WORRY],
   guide="Founder-style conversation. Ask about ownership, shipping speed, handling ambiguity, wearing many hats, why this startup and this stage, a project built end to end, trade-offs under constraints, and how they would work with no process. Informal but sharp. Probe for evidence of initiative and speed, not polish.",
   research="the startup's product, funding and investors, team, tech stack, culture and reported hiring process",
   plan=[P("Product, funding and investors", "What the startup builds, who its customers are, its funding stage, total raised and investors, and any news in the last 12 months (launches, hires, layoffs, rounds). Use its own site and blog, press and funding databases."),
         P("Founders, team and culture", "Who the founders and key leaders are, their backgrounds, how they talk publicly about hiring and values, team size, and culture signals from employee reviews and posts."),
         P("Tech stack and what the role really needs", "The tech stack and engineering practices (engineering blog, job posts, GitHub) and what this exact role needs day to day at a company of this stage."),
         P("How they hire", "The reported hiring process for this startup or similar startups at the same stage: rounds, take-homes, founder interviews and typical questions. Separate confirmed facts from candidate reports."),
         P('Market size and growth', "Market size (TAM, SAM or the best available estimate), growth rate and the main trends in this startup's market, with the year and source of every figure."),
         P("Competitors and positioning", "The direct and indirect competitors, how this startup differs, its position and any market-share or ranking data, and what rivals recently launched or raised."),
         P("Business model and traction", "How it makes money, pricing, customers, reported revenue, users or growth figures, funding rounds with dates and amounts, headcount and any signs of runway or layoffs.")],
   sections=[S("company", "Startup snapshot", "building-2", "Product, customers, stage, funding, investors, recent news"),
             S("team", "Founders and culture", "users", "Who to expect, how they think, culture signals and red flags to probe"),
             S("role", "What this role needs", "wrench", "Skills and stack that matter most for this role at this stage"),
             S("process", "How they hire", "route", "Rounds and formats, labelled confirmed or candidate-reported"),
             S('market', 'Market size and growth', 'trending-up', 'Market size, growth rate and trends, every figure with its year and source'),
             S('competition', 'Competitors and positioning', 'swords', 'Main competitors, how this startup differs, funding or share of rivals'),
             S('model', 'Business model and traction', 'coins', 'How it earns, pricing, customers, funding rounds, headcount and growth signals'),
             S("reports", "What people who did this say", "messages-square", "Experiences, real questions and tips from forums, reviews and videos. Name the source and how many separate accounts agree; label as candidate-reported"),
             S("fit", "Your gaps and angles", "target", "Where the candidate's profile is strong or thin for this startup, and what to prepare")],
   evidence=dict(where='Glassdoor, Blind, Reddit (r/startups, r/cscareerquestions, r/ExperiencedDevs), Hacker News hiring threads, LinkedIn posts, and posts by the founders or employees', video='"{company}" {position} interview experience; startup interview process; how I got hired at {company}'),
   anim=dict(sig="sparks", c=["#ff7a45", "#ff3d8b", "#ffc247"], title="Digging into the startup", speed=1.0),
   eval="ownership, speed, initiative, concrete shipped examples, honest motivation, technical depth at the role's level",
   weights=dict(technical=8, system_design=6, communication=6, behavioural=6, strategic=7, company=8)),

 "employment": dict(label="Corporate job", icon="briefcase", blurb="Established companies and structured panels", company_label="Company", position_label="Job title",
   doc_label="Job description", duration=45, format="Structured panel: role skills + behavioural", base="standard", panel=["Sarah", "Mask", "Alex"],
   fields=[F("level", "Seniority", "Seniority of the role", "select", opts="Entry|Mid|Senior|Lead or manager|Executive", sec=OPP),
           F("industry", "Industry", "Industry or sector", "text", "e.g. Banking, logistics, healthcare", sec=OPP),
           F("skills", "Key skills in ad", "The three or four requirements in the job ad that matter most", "text", "e.g. stakeholder management, SQL, budgeting", sec=OPP),
           F("why", "Why this company", "Why this company and this role?", "textarea", "Be specific: what do you know about them that made you apply?"),
           F("win", "Best achievement", "Your strongest achievement in a similar role, with numbers if you have them", "textarea", "e.g. Cut reporting time from 3 days to 4 hours, saving about 20 hours a week"),
           F("gap", "Possible question marks", "Anything an interviewer might question? (gap, career change, short job, missing skill)", "textarea", "They will notice it, so prepare an honest answer"),
           F("stage", "Interview stage", "Which stage is this?", "select", opts="HR screening|Hiring manager|Technical or case round|Panel or final round|Not sure", sec=INT),
           F("fmt", "Format", "Format", "select", opts="Phone or video screen|In-person panel|Competency-based|Case study or presentation|Not sure", sec=INT), WORRY],
   guide="Structured corporate panel. Ask role-specific questions taken from the job description, STAR-style behavioural questions, stakeholder management, process and compliance awareness, career progression, and why this company. Professional and evidence-seeking.",
   research="the company, the role's requirements, hiring stages, competencies and candidate-reported questions",
   plan=[P("Company and business context", "What the company does, its size, strategy, recent results and news, industry position and main competitors."),
         P("The role and what it demands", "Typical responsibilities, required skills, tools and level expectations for this job title at this company, matched to the job description."),
         P("Hiring process and stages", "The official hiring stages and timeline from the company's careers pages, plus reported stages and assessments (tests, case studies, panels)."),
         P("Questions and values they assess", "Candidate-reported interview questions for this company and role, and the values or leadership principles used to assess behavioural answers."),
         P("Financial health and competitors", "Revenue, profit and headcount trends, recent results, layoffs or hiring waves, and the main competitors with how the company ranks against them."),
         P("Pay, culture and work life", "Reported pay bands for this job title and level, benefits, working pattern and what employees say about culture, managers and progression, with the source type."),
         P("Practical and technical assessments", "Any take-home, live-coding, case-study, presentation or in-tray exercise used for this role or similar ones at this company, its format, length and what is marked.")],
   sections=[S("company", "Company briefing", "building-2", "What they do, strategy, news and competitors"),
             S("role", "What the role demands", "clipboard-list", "Responsibilities, must-have skills and tools, level expectations"),
             S("process", "Hiring process", "route", "Stages and assessments, labelled confirmed or candidate-reported"),
             S("values", "Values and competencies assessed", "scale", "What behavioural answers are measured against"),
             S('financials', 'Financial health and competitors', 'bar-chart-3', 'Results, headcount trends, rivals and how the company ranks'),
             S('culture', 'Pay, culture and work life', 'users', 'Reported pay bands, benefits, culture and progression'),
             S('assessments', 'Practical and technical assessments', 'clipboard-check', 'Take-home, live-coding, case or presentation exercises and what is marked'),
             S("reports", "What people who did this say", "messages-square", "Experiences, real questions and tips from forums, reviews and videos. Name the source and how many separate accounts agree; label as candidate-reported"),
             S("fit", "Your gaps and angles", "target", "Where the candidate's CV is strong or thin for this role, and how to handle question marks")],
   evidence=dict(where='Glassdoor, Indeed, Blind, Reddit, LinkedIn posts, Quora and professional forums for this industry', video='"{company}" {position} interview experience; how I got hired at {company}; {position} interview questions'),
   anim=dict(sig="rings", c=["#2f80ff", "#14c9c9", "#6aa0ff"], title="Building your company briefing", speed=0.8),
   eval="structured STAR answers, role-specific knowledge, clarity, evidence and specifics, professionalism",
   weights=dict(technical=7, system_design=4, communication=8, behavioural=8, strategic=5, company=6)),

 "internship": dict(label="Internship", icon="backpack", blurb="Entry-level technical and behavioural rounds", company_label="Company or programme", position_label="Internship role",
   doc_label="Internship posting", duration=30, format="Fundamentals + potential + behavioural", base="standard", panel=["Sarah", "Mask", "Alex"],
   fields=[F("year", "Year of study", "Course and year of study", "text", "e.g. BSc Computer Science, year 3", sec=OPP),
           F("length", "Length and dates", "Internship length and dates", "text", "e.g. 12 weeks, June to August", sec=OPP),
           F("skills", "Skills you can show", "Skills you can show, not just list", "text", "e.g. Python, SQL, Git, teamwork on a group project"),
           F("projects", "Projects", "Projects or coursework you will talk about", "textarea", "Name them and say what you personally did and what you learned"),
           F("why", "Why this company", "Why this company, and why this kind of internship?", "textarea", "What do you want to learn there?"),
           F("worry2", "Little experience", "What do you think they will see as your weak spot?", "textarea", "e.g. no previous internship, low grades in one module", sec=INT),
           F("rounds", "Rounds", "What stages do you expect?", "select", opts="Online assessment|Phone screen|Technical interview|Behavioural interview|Group assessment day|Not sure", sec=INT), WORRY],
   guide="Entry-level interview about fundamentals and potential. Ask about coursework and projects, how they learn, basic technical questions at student level, teamwork, motivation for this company and availability. Encouraging but still rigorous; do not expect industry experience.",
   research="the internship programme, intern selection stages, expected skills, reported questions and conversion to full-time",
   plan=[P("The internship programme", "What the programme involves: length, teams and projects, eligibility, intern outcomes, and conversion to full-time offers."),
         P("How interns are selected", "The selection stages (online assessment, video interview, technical or behavioural rounds, assessment day), timeline and what each stage tests."),
         P("Skills and questions at intern level", "Skills expected from students, reported interview questions, typical coding or case problems at intern level, and behavioural topics."),
         P("Company and early-careers culture", "The company's mission and values and what past interns say about the experience."),
         P("Pay, conversion and outcomes", "Intern pay, how many interns get full-time offers, typical projects and intern reviews of the experience."),
         P("The company and its competitors", "What the company does, its size and results, its rivals and where interns fit in the business.")],
   sections=[S("programme", "The programme", "backpack", "Length, projects, eligibility, conversion to full-time"),
             S("process", "How interns are selected", "route", "Stages and what each one tests, labelled confirmed or candidate-reported"),
             S("skills", "What to be able to show", "wrench", "Student-level skills and example problems"),
             S("culture", "Culture and what interns say", "heart-handshake", "Values and what past interns report"),
             S('outcomes', 'Pay, conversion and outcomes', 'badge-dollar-sign', 'Intern pay, offer conversion, typical projects and reviews'),
             S('company', 'The company and its competitors', 'building-2', 'What they do, size, results and rivals'),
             S("reports", "What people who did this say", "messages-square", "Experiences, real questions and tips from forums, reviews and videos. Name the source and how many separate accounts agree; label as candidate-reported"),
             S("fit", "Your gaps and angles", "target", "How to turn the candidate's coursework and projects into evidence, and cover the weak spot they named")],
   evidence=dict(where='Reddit (r/csMajors, r/internships and subject communities), Glassdoor, Blind, The Student Room and LinkedIn posts', video='"{company}" {position} internship interview experience; how I got the {company} internship'),
   anim=dict(sig="ripple", c=["#34d399", "#a3e635", "#22d3ee"], title="Mapping your internship route", speed=1.1),
   eval="fundamentals, learning ability, project explanations, enthusiasm backed by specifics, teamwork",
   weights=dict(technical=7, system_design=3, communication=8, behavioural=8, strategic=4, company=6)),

 "graduate": dict(label="Graduate programme", icon="award", blurb="Trainee schemes and assessment-style interviews", company_label="Employer", position_label="Programme or stream",
   doc_label="Programme brochure or job ad", duration=40, format="Competency-based + motivation + situational", base="standard", panel=["Sarah", "Tom", "Mask"],
   fields=[F("degree", "Degree", "Degree, subject and classification or GPA", "text", "e.g. BSc Economics, 2:1 expected", sec=OPP),
           F("grad", "Graduation", "Graduation year", "text", "e.g. 2027", sec=OPP),
           F("assess", "Assessment format", "How will you be assessed?", "select", opts="Panel interview|Competency-based|Case study|Assessment centre with several tasks|Not sure", sec=OPP),
           F("competencies", "Competencies", "Competencies the scheme lists, if you know them", "textarea", "e.g. teamwork, resilience, commercial awareness", sec=OPP),
           F("sector", "Why sector", "Why this sector, and why this employer rather than a competitor?", "textarea", "Mention something specific about them"),
           F("lead", "Leadership example", "Your best example of leadership or teamwork", "textarea", "Situation, what you did, result"),
           F("fail", "Setback", "A time something went wrong and what you did about it", "textarea", sec=INT), WORRY],
   guide="Competency-based, assessment-centre style. Ask about leadership, resilience, teamwork, commercial awareness, motivation for the programme and sector, and include one situational-judgement scenario. Use the employer's published competencies where known.",
   research="the graduate scheme, assessment stages, published competencies, sector news and reported questions",
   plan=[P("The scheme", "How the programme is structured: streams, rotations, training, locations, and what graduates go on to do."),
         P("Assessment stages", "The stages (online tests such as numerical and situational judgement, video interview, assessment centre exercises, final interview), timeline and tips from official sources and candidate reports."),
         P("Competencies and values", "The employer's published competency framework and values, and what strong evidence looks like for each."),
         P("Sector and commercial awareness", "Recent sector news and trends, the employer's market position and the commercial-awareness topics a graduate should discuss."),
         P("Pay, progression and retention", "Starting salary, progression, rotations, qualifications supported and how many graduates stay, from official and reported sources."),
         P("Assessment centre exercises in detail", "The tests, group exercises, case studies and video or phone stages used, with formats, timings and what assessors mark.")],
   sections=[S("scheme", "The scheme", "award", "Structure, rotations, training, outcomes"),
             S("process", "Assessment stages", "route", "Online tests, video, assessment centre and interview, labelled confirmed or candidate-reported"),
             S("competencies", "Competencies to evidence", "list-checks", "Published competencies and what good evidence looks like"),
             S("commercial", "Commercial awareness", "newspaper", "Sector trends and employer news to be able to discuss"),
             S('pay', 'Pay, progression and retention', 'badge-dollar-sign', 'Salary, rotations, support and retention'),
             S('exercises', 'Assessment exercises', 'clipboard-check', 'Each test and exercise, its format and what is marked'),
             S("reports", "What people who did this say", "messages-square", "Experiences, real questions and tips from forums, reviews and videos. Name the source and how many separate accounts agree; label as candidate-reported"),
             S("fit", "Your gaps and angles", "target", "Which competencies the candidate already has evidence for and which need a story")],
   evidence=dict(where='The Student Room, Reddit, Glassdoor, Wall Street Oasis for finance roles, and graduate career forums', video='"{company}" graduate scheme assessment centre experience; {company} graduate interview questions'),
   anim=dict(sig="orbits", c=["#6366f1", "#f5b942", "#8b5cf6"], title="Building your assessment briefing", speed=0.9),
   eval="competency evidence, commercial awareness, structure, motivation, situational judgement",
   weights=dict(technical=4, system_design=2, communication=8, behavioural=9, strategic=7, company=7)),

 "admission": dict(label="University admission", icon="school", blurb="Undergraduate and postgraduate interviews", company_label="University", position_label="Course or programme",
   doc_label="Programme page or your personal statement", duration=25, format="Academic interview", base="standard", panel=["Nia", "Elena"],
   fields=[F("level", "Level", "Level", "select", opts="Undergraduate|Master's|PhD", sec=OPP),
           F("country", "Country", "Country of the university", "text", "e.g. United Kingdom", sec=OPP),
           F("mode", "Format", "Interview format", "select", opts="One-to-one|Panel|Group|Written test and interview|Not sure", sec=OPP),
           F("background", "Strong subjects", "Subjects and grades you are strongest in", "textarea", "e.g. Maths A*, Physics A, Further Maths in progress"),
           F("statement", "Motivation", "Why this subject? Your real reason, in your own words", "textarea", "What made you curious about it?"),
           F("reading", "Reading and projects", "Books, projects, research, competitions or experiences related to the course", "textarea", "Only things you actually know well enough to discuss"),
           F("topic", "Topic to discuss", "One topic in the subject you could discuss for five minutes", "text", "e.g. how vaccines are tested, or the causes of inflation", sec=INT),
           F("whyuni", "Why this university", "Why this university specifically?", "text", "A module, lecturer, lab or approach that attracted you", sec=INT), WORRY],
   guide="Academic admissions interview. Ask why this course, intellectual curiosity, discuss one topic from their subject in depth, ask about books, projects or research they have engaged with, how they approach a problem they have not seen, and plans after graduation. No corporate language; value thinking over memorised answers.",
   research="the university and course, admissions criteria, how interviews are run, typical academic questions and what the department values",
   plan=[P("The course and department", "Curriculum, modules, research strengths, staff interests and what makes this course distinctive."),
         P("Admissions criteria and process", "Entry requirements, selection stages, whether and how interviews or admissions tests run, and deadlines, from the university's own pages."),
         P("What interviewers ask", "Typical and reported academic interview questions for this subject, example problems, and how interviewers want candidates to reason out loud."),
         P("Current topics in the subject", "Five or six live debates, recent developments and key reading in the field that a strong applicant could discuss."),
         P("Rankings, acceptance and outcomes", "Acceptance rates, typical offer requirements, rankings and graduate outcomes for this course, with years."),
         P("Faculty, research and course content", "Key modules, research strengths and well-known academics in the department, the things interviewers draw questions from.")],
   sections=[S("course", "The course and department", "school", "Modules, research strengths, what makes it distinctive"),
             S("admissions", "Admissions criteria and process", "clipboard-check", "Requirements, tests, interview format, deadlines (official sources first)"),
             S("questions", "What interviewers ask", "message-circle-question", "Typical academic questions and how to reason aloud"),
             S("topics", "Current topics to discuss", "lightbulb", "Debates and developments in the subject"),
             S('outcomes', 'Rankings, acceptance and outcomes', 'bar-chart-3', 'Acceptance rates, offer requirements, rankings and outcomes'),
             S('faculty', 'Faculty, research and course content', 'graduation-cap', 'Modules, research strengths and who teaches'),
             S("reports", "What people who did this say", "messages-square", "Experiences, real questions and tips from forums, reviews and videos. Name the source and how many separate accounts agree; label as candidate-reported"),
             S("fit", "Your gaps and angles", "target", "How to connect the candidate's strengths and reading to this course")],
   evidence=dict(where="The Student Room, Reddit (r/ApplyingToCollege, r/UniUK, r/gradadmissions), College Confidential, Quora and applicants' blogs", video='"{company}" {position} admissions interview experience; how I got into {company} {position}'),
   anim=dict(sig="dust", c=["#8b5cf6", "#38bdf8", "#e879f9"], title="Exploring your course", speed=0.6),
   eval="intellectual curiosity, reasoning out loud, subject depth, motivation for the course, clarity",
   weights=dict(technical=6, system_design=2, communication=8, behavioural=5, strategic=7, company=6)),

 "scholarship": dict(label="Scholarship", icon="medal", blurb="Merit, leadership and impact panels", company_label="Scholarship and awarding body", position_label="Level, for example Master's",
   doc_label="Scholarship criteria or your essay", duration=35, format="Selection panel", base="advanced", panel=["Elena", "Nia", "Tom"],
   fields=[F("country", "Destination", "Study destination and university", "text", "e.g. Master's in Public Health, University of Edinburgh", sec=OPP),
           F("field", "Field", "Field of study", "text", sec=OPP),
           F("impact", "Leadership and impact", "Leadership and community impact you will highlight", "textarea", "Numbers help: people reached, money raised, outcomes"),
           F("hard", "Challenge overcome", "A real challenge you overcame", "textarea", "What was at stake and what did you do?"),
           F("goal", "Goal and giving back", "Your long-term goal and how you will give back", "textarea", "Concrete: what will you do within five years of finishing?"),
           F("awards", "Other awards", "Other awards, roles or recognition", "textarea"),
           F("why", "Why you", "Why should they fund you rather than another strong candidate?", "textarea", sec=INT), WORRY],
   guide="Scholarship selection panel. Ask about purpose, leadership, community impact, adversity overcome, long-term vision, why they deserve funding over others and how they will give back. Probe for specific evidence and outcomes, not adjectives.",
   research="the scholarship's selection criteria, past awardee profiles, how interviews run, values the funder stresses and reported questions",
   plan=[P("The funder and its values", "The awarding body's mission, values and funding priorities, and what it says it looks for."),
         P("Selection criteria and process", "Official criteria, stages, panel makeup, timeline and the interview format."),
         P("Past awardees", "Public profiles of previous recipients, what they emphasised and the patterns across them."),
         P("Reported interview questions", "Reported interview questions and themes, and common pitfalls candidates mention."),
         P("Success rates, award size and conditions", "How many apply and win, what the award covers, its conditions, obligations and deadlines."),
         P("Application documents and common mistakes", "The documents, essays and references required, how they are scored and the mistakes reviewers mention.")],
   sections=[S("funder", "The funder and its values", "landmark", "Mission, priorities and what they say they want"),
             S("criteria", "Selection criteria and process", "clipboard-check", "Official criteria, stages and format"),
             S("awardees", "What past awardees look like", "users", "Patterns across recipients"),
             S("questions", "Questions to expect", "message-circle-question", "Reported themes and pitfalls"),
             S('numbers', 'Success rates and award size', 'bar-chart-3', 'Applicants vs winners, what is funded, conditions and deadlines'),
             S('documents', 'Documents and common mistakes', 'file-text', 'Required documents, scoring and mistakes reviewers mention'),
             S("reports", "What people who did this say", "messages-square", "Experiences, real questions and tips from forums, reviews and videos. Name the source and how many separate accounts agree; label as candidate-reported"),
             S("fit", "Your gaps and angles", "target", "Which of the candidate's stories match the criteria and which evidence is missing")],
   evidence=dict(where="Reddit (r/scholarships), awardees' blogs and LinkedIn posts, Quora and scholarship forums", video='"{company}" scholarship interview experience; how I won the {company} scholarship'),
   anim=dict(sig="stars", c=["#fbbf24", "#f59e0b", "#fde68a"], title="Studying the selection panel", speed=0.7),
   eval="purpose and vision, evidence of impact, leadership, authenticity, fit with the funder's values",
   weights=dict(technical=3, system_design=1, communication=8, behavioural=8, strategic=9, company=6)),

 "visa": dict(label="Visa practice", icon="plane", blurb="Student and business visa practice. Not a prediction", company_label="Destination country", position_label="Visa type",
   doc_label="Your application summary, admission or invitation letter", duration=10, format="Short consular-style interview", base="standard", panel=["Michael"],
   fields=[F("from", "Applying from", "Country and city where you will be interviewed", "text", "e.g. Lagos, Nigeria", sec=OPP),
           F("purpose", "Purpose", "Purpose of travel or study, in plain words", "textarea", "e.g. Master's in Data Science at the University of Leeds, starting September", sec=OPP, req=True),
           F("host", "Host", "School, employer or host in the destination", "text", sec=OPP),
           F("stay", "Length of stay", "Planned length of stay", "text", "e.g. 12 months", sec=OPP),
           F("funding", "Funding", "Who is paying?", "select", opts="Self or family|Scholarship|Employer or sponsor|Loan", sec=YOU),
           F("fundnote", "Funding detail", "Amounts and proof of funds you can show", "text", "Be exact: who pays how much, and which document proves it"),
           F("ties", "Ties home", "Ties to your home country (family, job, property, plans after)", "textarea", "Only real ones"),
           F("travel", "Travel history", "Previous travel, and any earlier visa refusals (be honest)", "text", "e.g. visited the UK in 2023; no refusals", sec=INT), WORRY],
   guide="Consular-officer style: short, direct, closed questions, one at a time, one or two sentences. Cover purpose, who pays and proof, ties to the home country and plans to return, course or job details, and previous travel. Check consistency between answers and politely flag contradictions. This is practice only: never coach the candidate to say anything untrue; reward honest, consistent, concise answers.",
   research="publicly available official requirements for this visa and country, commonly asked practice questions and documents; never predict approval",
   plan=[P("Official requirements", "The official government or embassy page for this visa and country: eligibility, required documents, financial requirements and fees. Only official sources count as confirmed."),
         P("How the interview works", "What the visa interview is like for this visa type and country: length, language, typical flow and what officers look for in published guidance."),
         P("Commonly asked practice questions", "Typical question categories (purpose, funding, ties, plans) from official guidance, reputable advisers and candidate reports."),
         P("Why applications are refused, in general", "Publicly documented general grounds for refusal for this visa type, to understand what honest, consistent preparation should cover. Never predict a decision."),
         P("Current fees, times and recent changes", "Official fees, processing times and rule or policy changes in the last year for this route."),
         P("Documents and financial evidence", "The documents and financial proof the officer expects for this purpose and nationality, and what is commonly missing.")],
   sections=[S("requirements", "Official requirements", "file-check", "Eligibility, documents, funds, fees (official sources only for confirmed)"),
             S("process", "How the interview works", "route", "Format, length, flow"),
             S("questions", "Questions to practise", "message-circle-question", "Purpose, funding, ties and plans"),
             S("consistency", "Consistency checklist", "list-checks", "Facts the candidate must keep identical across documents and answers"),
             S('fees', 'Fees, times and recent changes', 'calendar-clock', 'Official fees, processing times, rule changes'),
             S('documents', 'Documents and financial evidence', 'file-check', 'What to bring and what is commonly missing'),
             S("reports", "What applicants report", "messages-square", "Anecdotes from forums and videos about the interview, labelled candidate-reported, never as official guidance. Say how many separate accounts agree"),
             S("fit", "Gaps in your preparation", "target", "Missing proof, vague answers or details to confirm before the real interview")],
   evidence=dict(where='Reddit (r/f1visa, r/USVisa, r/immigration and the matching forum for the destination), VisaJourney, Quora and travel forums. These are anecdotes, not official guidance', video='{position} {company} visa interview experience; {company} embassy visa interview questions'),
   anim=dict(sig="scan", c=["#38bdf8", "#e2e8f0", "#3b82f6"], title="Checking official requirements", speed=0.8),
   eval="honesty, consistency across answers, brevity, clarity on purpose, funding and ties",
   weights=dict(technical=1, system_design=0, communication=9, behavioural=8, strategic=5, company=3)),

 "fellowship": dict(label="Fellowship", icon="microscope", blurb="Research and professional fellowships", company_label="Fellowship and institution", position_label="Area or field",
   doc_label="Call for applications or your proposal", duration=40, format="Research and fit panel", base="advanced", panel=["Elena", "David", "Tom"],
   fields=[F("duration", "Duration", "Duration and funding of the fellowship", "text", "e.g. 2 years, stipend plus research costs", sec=OPP),
           F("host", "Host and mentor", "Host group or mentor, and why them", "textarea", "Name a paper or project of theirs that connects to yours", sec=OPP),
           F("topic", "Your project", "Your project in three sentences", "textarea", "Question, method, why it matters"),
           F("achieve", "Track record", "Key achievements and outputs", "textarea", "Publications, grants, tools, talks"),
           F("fit", "Why this fellowship", "Why this fellowship rather than other funding?", "textarea"),
           F("risk", "Biggest risk", "The biggest risk in your project and how you would handle it", "textarea", sec=INT),
           F("change", "Changed mind", "Something that would make you change your approach", "text", sec=INT), WORRY],
   guide="Research and professional panel. Ask about the significance of the project, methodology, feasibility, expected contribution, track record, why this fellowship and mentor fit, and risks with mitigation. Challenge claims politely and ask what would change their mind.",
   research="the fellowship's aims, selection criteria, past fellows, the host group's work and reported questions",
   plan=[P("The fellowship", "Aims, funder, duration, funding, eligibility, selection criteria and number of awards."),
         P("The host group and mentors", "The institution's or mentor's research themes, recent publications and how the group works."),
         P("Past fellows and what got funded", "Profiles of past fellows and the kinds of projects funded."),
         P("Review process and questions", "Stages, panel makeup and typical questions about significance, method and feasibility."),
         P("Funding, success rates and obligations", "Stipend and funding amounts, number of applicants vs fellows, obligations and reporting during and after the fellowship.")],
   sections=[S("fellowship", "The fellowship", "microscope", "Aims, funding and eligibility"),
             S("host", "The host group", "flask-conical", "Themes, recent papers and how your project connects"),
             S("fellows", "Past fellows", "users", "Who succeeded and what got funded"),
             S("review", "Review process and questions", "message-circle-question", "Stages and typical challenges"),
             S('funding', 'Funding, success rates and obligations', 'coins', 'Amounts, applicants vs fellows, obligations'),
             S("reports", "What people who did this say", "messages-square", "Experiences, real questions and tips from forums, reviews and videos. Name the source and how many separate accounts agree; label as candidate-reported"),
             S("fit", "Your gaps and angles", "target", "Weak points in significance, method or fit and how to address them")],
   evidence=dict(where="Fellows' blogs, Reddit (r/AskAcademia, r/PhD), LinkedIn posts and academic Twitter or Mastodon threads", video='"{company}" fellowship interview experience; how I won the {company} fellowship'),
   anim=dict(sig="network", c=["#2dd4bf", "#a78bfa", "#60a5fa"], title="Mapping the research landscape", speed=0.8),
   eval="significance, method and feasibility, track record, fit, handling criticism",
   weights=dict(technical=7, system_design=3, communication=7, behavioural=4, strategic=8, company=6)),

 "pitch": dict(label="Investor pitch", icon="trending-up", blurb="Accelerator and investor Q&A", company_label="Your startup name", position_label="Investor or event, for example Y Combinator or an angel round",
   doc_label="Pitch deck text or one-pager", duration=20, format="Pitch + investor Q&A", base="advanced", panel=["Victoria", "Peter", "Tom"],
   fields=[F("problem", "Problem", "The problem and who has it, in one sentence", "text", "e.g. Buyers of used phones online get scammed and have no safe way to pay", sec=OPP, req=True),
           F("solution", "Solution", "Your solution, in one sentence", "text", sec=OPP),
           F("stage", "Stage", "Stage", "select", opts="Idea|MVP built|Early users or revenue|Scaling", sec=OPP),
           F("market", "Market", "Target customers and where you start", "text", "e.g. Nigerian sellers of used phones on social marketplaces", sec=OPP),
           F("model", "Business model", "How you make money and your price", "text", "e.g. 10% commission per completed sale, average sale $200", sec=OPP),
           F("traction", "Traction", "Traction so far (users, revenue, pilots, waitlist). Write 'none' if none.", "textarea", "Numbers and dates, not adjectives", sec=YOU),
           F("rivals", "Alternatives", "What do customers use today instead, and who competes with you?", "textarea", "Name real alternatives, even if they are not startups", sec=YOU),
           F("founders", "Founders", "Who is building this and why are you the right person to do it?", "textarea", sec=YOU),
           F("raising", "The ask", "What you are asking for and what it funds", "textarea", "e.g. $250k for 12 months: 50% product, 30% launch and marketing, 20% legal and operations", sec=INT, req=True),
           F("numbers", "Numbers known", "Numbers you already know (market size, margins, cost per customer, runway)", "textarea", "Write what you have, even rough, and say where it came from", sec=INT),
           F("risk", "Biggest risk", "The biggest risk to the business", "text", sec=INT), WORRY],
   guide="Investor Q&A. Probe the problem and customer evidence, market size, traction metrics, unit economics and business model, competition and moat, the founders, use of funds, valuation logic, biggest risk and exit path. Interrupt vague claims and ask for numbers. Sceptical but fair.",
   research="the investor's thesis and portfolio, the startup's market with real figures, competitors, stage benchmarks and the questions investors ask founders",
   plan=[P("The investor or programme", "The investor's or accelerator's thesis, portfolio, stage and typical cheque size, partners' backgrounds, what they say they look for, and recent deals."),
         P("Your market, with numbers", "Market size and growth for this startup's space (TAM, SAM and a realistic first-year SOM), key trends and regulation. Give specific figures with the source and year, and say clearly when a figure is old or disputed."),
         P("Competitors and alternatives", "Direct competitors, substitutes and incumbents for this startup's customers: what they charge, how much they raised, how they differ, and what moat or weakness this startup could use."),
         P("Benchmarks and investor questions", "Benchmarks for this stage and sector (pricing and take rates, customer acquisition cost, conversion, margins), comparable round sizes and valuations, and the questions and objections investors raise with founders like this."),
         P("Funding landscape in this space", "Recent funding rounds, valuations and active investors in this sector and stage, with dates and amounts."),
         P("Terms and valuation benchmarks", "Typical round sizes, valuation ranges and terms for this stage and sector, and the metrics investors expect.")],
   sections=[S("investor", "Investor snapshot", "landmark", "Thesis, portfolio, cheque size, what they look for"),
             S("market", "Market numbers you can quote", "bar-chart-3", "Sized with source and year; flag old or disputed figures"),
             S("competition", "Competitors and your edge", "swords", "Who you will be compared to and where you win or lose"),
             S("benchmarks", "Benchmarks for your stage", "gauge", "Pricing, margins, CAC, comparable rounds"),
             S("objections", "Likely objections and strong answers", "shield-alert", "What investors will push on and what a convincing reply contains"),
             S('landscape', 'Funding landscape', 'landmark', 'Recent rounds, valuations and active investors in this space'),
             S('terms', 'Terms and valuation benchmarks', 'scale', 'Round sizes, valuation ranges and expected metrics'),
             S("reports", "What people who did this say", "messages-square", "Experiences, real questions and tips from forums, reviews and videos. Name the source and how many separate accounts agree; label as candidate-reported"),
             S("fit", "Gaps in your pitch right now", "target", "Missing numbers, vague claims and unanswered questions in what the founder wrote")],
   evidence=dict(where="Reddit (r/startups, r/Entrepreneur), founders' and investors' blogs, Hacker News, and podcast or newsletter write-ups about what investors ask", video='accelerator pitch interview questions; investor pitch teardown; what investors ask founders at {position}'),
   anim=dict(sig="bars", c=["#10b981", "#22d3ee", "#84cc16"], title="Sizing your market and investors", speed=1.0),
   eval="evidence and numbers, clarity of the ask, handling objections, market and competition awareness, conviction without exaggeration",
   weights=dict(technical=4, system_design=2, communication=8, behavioural=3, strategic=10, company=8)),

 "certification": dict(label="Certification", icon="badge-check", blurb="Technical and competency assessments", company_label="Certifying body", position_label="Certification name",
   doc_label="Exam guide or syllabus", duration=30, format="Oral or scenario-based exam", base="standard", panel=["Alex", "David"],
   fields=[F("level", "Level", "Level", "select", opts="Foundation|Associate|Professional|Expert", sec=OPP),
           F("motive", "Why this exam", "Why this certification, and why now?", "textarea", "e.g. I want to move from support into cloud engineering and employers keep asking for it"),
           F("format", "Exam format", "Exam format", "select", opts="Oral exam|Scenario-based|Mixed|Not sure", sec=OPP),
           F("topics", "Domains", "Exam domains or topics (from the exam guide)", "textarea", sec=OPP),
           F("experience", "Hands-on experience", "Hands-on experience you already have", "text", "e.g. 2 years administering AWS in production"),
           F("weak", "Weak domains", "Domains you find hardest", "textarea", "We will practise these more"),
           F("tried", "Previous attempts", "Previous attempts and how it went", "text", sec=INT), WORRY],
   guide="Examiner style. Ask scenario-based questions drawn from the syllabus domains, make the candidate justify decisions, ask about standards and best practice, edge cases and troubleshooting steps. Precise and fair.",
   research="the certification's exam domains, format, pass criteria and commonly tested scenarios",
   plan=[P("The exam", "The official exam guide: domains and weightings, format, duration, pass mark, prerequisites and retake policy."),
         P("Domain by domain", "The key concepts, standards and frameworks inside each exam domain."),
         P("Scenarios and common traps", "Typical scenario questions, frequently confused concepts and mistakes candidates report."),
         P("Versions and official study resources", "Current exam version and recent changes, and the official study resources."),
         P("Pass rates, scoring and exam rules", "Pass rates, passing score, how the exam is scored, retake rules, cost and exam-day rules."),
         P("Question formats with examples", "Question types (multiple choice, scenario, lab, case), their weighting and sample questions from official guides.")],
   sections=[S("exam", "The exam", "badge-check", "Domains, weightings, format and pass mark"),
             S("domains", "Domain by domain", "layers", "Key concepts and standards per domain"),
             S("traps", "Scenarios and common traps", "triangle-alert", "What is commonly tested and confused"),
             S("resources", "Official resources", "book-open", "Study material and current version"),
             S('scoring', 'Pass rates, scoring and rules', 'bar-chart-3', 'Pass rates, passing score, retakes, cost and exam-day rules'),
             S('formats', 'Question formats', 'list-checks', 'Question types, weighting and official samples'),
             S("reports", "What people who did this say", "messages-square", "Experiences, real questions and tips from forums, reviews and videos. Name the source and how many separate accounts agree; label as candidate-reported"),
             S("fit", "Your gaps and angles", "target", "Weak domains against the weighting, and what to drill first")],
   evidence=dict(where='Reddit (the community for this certification), exam-review blogs, forums and LinkedIn posts from people who passed or failed', video='{position} exam experience; how I passed {position}; {position} exam tips'),
   anim=dict(sig="hex", c=["#06b6d4", "#3b82f6", "#a5f3fc"], title="Breaking down the exam", speed=0.9),
   eval="technical accuracy, justification of decisions, standards knowledge, troubleshooting method",
   weights=dict(technical=10, system_design=6, communication=5, behavioural=2, strategic=3, company=2)),
}
import copy as _copy

def _hackathon():
    """Hackathon presentation: you demo what you built and judges question it. Built from the investor-pitch profile, with its own fields, research angles and scoring."""
    p = _copy.deepcopy(PROFILES["pitch"])
    p.update(label="Hackathon presentation", icon="trophy", blurb="Demo day and judges' Q&A", company_label="Your project name", position_label="Hackathon or event, for example ETHGlobal, a university hackathon or a company challenge",
             doc_label="Slides, README or project write-up", duration=15, format="Demo + judges' Q&A", base="standard", panel=["Peter", "Victoria", "Alex"])
    p["fields"] = [F("problem", "Problem", "The problem and who has it, in one sentence", "text", "e.g. Students cannot find safe, cheap shared rides back to campus at night", sec=OPP, req=True),
                   F("solution", "What you built", "What you built, in one sentence", "text", sec=OPP, req=True),
                   F("theme", "Track or theme", "The hackathon track, theme or challenge you are answering", "text", "e.g. Fintech for Africa, or Best use of AI", sec=OPP),
                   F("works", "What works today", "What really works today, and what is mocked, hard-coded or still an idea", "textarea", "Be honest: judges test this in the demo", sec=OPP),
                   F("stack", "Tech and APIs", "Tech stack, APIs and tools you used", "text", "e.g. React, FastAPI, Postgres, Twilio, an LLM API", sec=OPP),
                   F("users", "Users and validation", "Who it is for, and anything that shows they want it (interviews, signups, a pilot). Write 'none' if none.", "textarea", sec=YOU),
                   F("rivals", "Alternatives", "What people use today instead, and who else is solving this?", "textarea", "Name real products, even big ones", sec=YOU),
                   F("built", "Your part", "What did you personally build, decide or design?", "textarea", sec=YOU),
                   F("next", "After the hackathon", "What happens next: will you keep building it, and how would it make money or reach users?", "textarea", sec=INT, req=True),
                   F("risk", "Biggest weakness", "The biggest weakness or risk of the project", "text", sec=INT), WORRY]
    p["guide"] = "Hackathon judging panel. Judges watch a short demo and then ask about the problem, who needs it, what really works versus what is mocked, technical depth and choices, why you, what makes it different from existing products, and what happens after the event. Time is short, so questions are direct. Fair, curious and quick to spot an overclaim."
    p["research"] = "the hackathon or event, its track and judging criteria, the product's space, the real products that compete with it, and the questions judges ask builders"
    p["plan"] = [P("The hackathon and its judges", "The event, its track or theme, sponsors, judging criteria, past winners and what judges say they reward, with the year and source."),
                 P("The problem space", "Who has this problem, how big it is, and the best available figures with year and source. Say when a figure is old or disputed."),
                 P("Competitors and alternatives", "Real products and past hackathon projects that solve the same problem for the same users, how they differ and what they lack."),
                 P("Technical choices and feasibility", "Whether the approach and the tools named are sound, common pitfalls for this kind of build, and what judges commonly test in a live demo."),
                 P("Judges' questions and objections", "Questions and objections judges raise with presenters at events like this, and what a convincing reply contains.")]
    p["sections"] = [S("investor", "Event and judges", "landmark", "The event, track, judging criteria and what past winners did"),
                     S("market", "The problem space in numbers", "bar-chart-3", "Sized with source and year; flag old or disputed figures"),
                     S("competition", "Competitors and your edge", "swords", "Who you will be compared to and where you win or lose"),
                     S("objections", "Likely judge questions and strong answers", "shield-alert", "What judges will push on and what a convincing reply contains"),
                     S("reports", "What people who did this say", "messages-square", "Experiences, real questions and tips from forums, reviews and videos. Name the source and how many separate accounts agree; label as candidate-reported"),
                     S("fit", "Gaps in your presentation right now", "target", "Vague claims, a demo that could fail and unanswered questions in what you wrote")]
    p["evidence"] = dict(where="Devpost, Reddit (r/hackathon), organisers' blogs, winners' write-ups and judges' posts", video="hackathon demo day judges questions; winning hackathon pitch; what judges ask at {position}")
    p["anim"] = dict(sig="bars", c=["#f59e0b", "#ef4444", "#8b5cf6"], title="Studying your event and rivals", speed=1.0)
    p["eval"] = "clarity of the problem, what truly works in the demo, technical depth, awareness of real competitors, your own story, handling hard questions without overclaiming"
    p["weights"] = dict(technical=8, system_design=5, communication=8, behavioural=3, strategic=7, company=5)
    return p

PROFILES["hackathon"] = _hackathon()
COMPETITOR_KINDS = ("pitch", "hackathon")   # the research understands the product and verifies real competitors for these
ORDER = ["startup", "employment", "internship", "graduate", "admission", "scholarship", "visa", "fellowship", "pitch", "hackathon", "certification"]


# ---------- required documents ----------
# Every interview type needs one thing the AI cannot guess: for a job it is your CV (your qualifications and what you have done before),
# for a pitch it is the deck, for a visa it is what you will show the officer. The new-interview flow asks for it as a required question
# (upload a file or paste the text; a CV already saved in the profile is offered automatically), its text is read and sent to the model
# so the questions that follow are about THIS person, and it is stored on the workspace (Workspace.documents) for research and interviews.
def D(key, short, q, help, ph, drop, profile_cv=False): return {"key": key, "short": short, "q": q, "help": help, "ph": ph, "drop": drop, "profile_cv": profile_cv}
_CV_JOB = D("cv", "Your CV", "Can I see your CV?", "This is how the interviewers learn your qualifications and what you have done before, so they ask about your real experience. Upload it or paste the text.", "Paste your CV here, or upload it below.", "Drop your CV here, or click to choose", True)
DOCS = {
    "startup": _CV_JOB, "employment": _CV_JOB, "internship": _CV_JOB, "graduate": _CV_JOB,
    "admission": D("cv", "CV or academic record", "Can I see your CV or academic record?", "Your grades, courses, projects and achievements are what an admissions panel will ask about. Upload it or paste the text.", "Paste your CV or a summary of your academic record here.", "Drop your CV or academic record here", True),
    "scholarship": D("cv", "Your CV", "Can I see your CV?", "Scholarship panels test your achievements, leadership and impact, so I need to know what you have actually done. Upload it or paste the text.", "Paste your CV here, or upload it below.", "Drop your CV here, or click to choose", True),
    "fellowship": D("cv", "CV or research summary", "Can I see your CV or a summary of your research?", "Your research, publications and experience decide which questions a fellowship panel asks. Upload it or paste the text.", "Paste your CV or research summary here.", "Drop your CV here, or click to choose", True),
    "visa": D("application", "Supporting documents", "What documents will you show the officer?", "List or paste what you will bring: offer or invitation letter, who pays and the proof, your plans back home, your travel history. Please leave out passport and bank account numbers.", "e.g. Offer letter from the University of Leeds, tuition paid, sponsor is my father (bank statement), I return to my family business in Lagos.", "Drop your documents summary here"),
    "hackathon": D("deck", "Slides or project write-up", "Can I see your slides or project write-up?", "Judges ask about what is on your slides and in your README, so this is how I make the questions realistic. Upload it or paste the text.", "Paste the text of your slides, README or project description here.", "Drop your slides or write-up here, or click to choose"),
    "pitch": D("deck", "Pitch deck", "Can I see your pitch deck?", "Investors' questions come from what is on your slides, so this is how I make them realistic. Upload it or paste the text from the slides.", "Paste the text of your deck or one-pager here.", "Drop your pitch deck here, or click to choose"),
    "certification": D("cv", "Your background", "Can I see your CV, or a summary of your related experience?", "What you already know decides which exam topics to press you on. Upload your CV or paste a few lines about your experience and study so far.", "Paste your CV or a short summary of your experience here.", "Drop your CV here, or click to choose", True),
}
def doc(kind): return DOCS.get(kind) or DOCS["employment"]

def profile(kind): return PROFILES.get(kind) or PROFILES["employment"]
def cards(): return [(k, PROFILES[k]["label"], PROFILES[k]["icon"], PROFILES[k]["blurb"]) for k in ORDER]

def form_sections(kind):
    """Fields grouped for the form, in order: opportunity, story, interview."""
    pf = profile(kind); out = []
    for title in (OPP, YOU, INT):
        fs = [f for f in pf["fields"] if f["sec"] == title]
        if fs: out.append({"title": title, "fields": fs})
    return out

EVIDENCE_STEPS = ["Experiences and reviews from people who did this", "Interview videos and transcripts"]
# Extra breadth for every type: fresh news, long-form write-ups, and the official paperwork. Each is searched on its own, in parallel with the rest.
EXTRA_STEPS = [
    P("Latest news and recent changes", "Find the newest news, announcements, rule or policy changes, leadership or programme changes and anything from the last 12 months that changes how this process or organisation works today. Give dates."),
    P("Blogs, newsletters and long write-ups", "Find long-form articles, blog posts, newsletters, podcasts and coaching write-ups by people who know this organisation, role or process well. Extract the practical lessons, the real questions and the mistakes to avoid."),
    P("Official documents, guidelines and PDFs", "Find the official documents: guidelines, handbooks, rubrics, FAQs, terms, application packs and PDFs. Extract the exact requirements, criteria, limits, dates and wording that the panel is likely to hold the candidate to."),
]

def research_steps(kind):
    """Labels shown while researching: the type's own angles, then forums and videos, then the two closing steps every type has."""
    return [p["label"] for p in profile(kind)["plan"]] + EVIDENCE_STEPS + [p["label"] for p in EXTRA_STEPS] + ["Writing your briefing", "Choosing your interviewers"]


# The new-interview flow asks in three parts: your application, why you chose it, then your documents.
# These are the questions that belong to the second part (the reasons), in the order they are asked.
WHY_KEYS = {"startup": ["why"], "employment": ["why"], "internship": ["why"], "graduate": ["sector"], "admission": ["statement", "whyuni"],
            "scholarship": ["goal", "why"], "visa": ["purpose", "ties"], "fellowship": ["fit"], "pitch": ["founders"], "hackathon": ["built"], "certification": ["motive"]}

# If the quick document check cannot reach the web or the AI, these are asked instead (the main document, such as the CV, is asked separately).
DEFAULT_DOCS = {
    "startup": [("job_post", "Job post or startup one-pager", "The panel reads what the role really asks for.", True), ("portfolio", "Portfolio, GitHub or project write-up", "Founders look for something you built.", False)],
    "employment": [("job_ad", "Job description", "Questions follow the requirements in the ad.", True), ("references", "Reference list or recommendation letters", "Some employers ask for them at final stage.", False)],
    "internship": [("posting", "Internship posting", "The panel tests the skills the posting lists.", True), ("transcript", "Academic transcript", "Many internships ask for your grades.", False)],
    "graduate": [("brochure", "Programme brochure or job ad", "Shows the competencies they assess.", True), ("transcript", "Degree transcript or predicted results", "Graduate schemes check your classification.", True)],
    "admission": [("statement", "Personal statement", "Admissions panels question what you wrote.", True), ("transcript", "Academic transcript", "They ask about your grades and subjects.", True), ("references", "Reference letters", "Often discussed at interview.", False)],
    "scholarship": [("essay", "Scholarship essay or personal statement", "Panels question what you wrote.", True), ("admission_letter", "Admission or offer letter", "Shows where you will study.", False), ("references", "Reference letters", "Referees are often named in the interview.", False)],
    "visa": [("admission_letter", "Admission or invitation letter", "The officer checks why you are travelling.", True), ("funds", "Proof of funds or sponsor letter", "Funding is checked closely.", True), ("ties", "Proof of ties to your home country", "Job letter, property or family ties.", True)],
    "fellowship": [("proposal", "Research proposal", "The panel questions your project.", True), ("references", "Reference letters", "Referees are often named.", False)],
    "pitch": [("financials", "Financial model or key numbers", "Investors test your numbers.", True), ("traction", "Traction evidence (metrics, pilots, letters of intent)", "Proof beats claims.", False)],
    "hackathon": [("demo", "Demo script or screenshots", "Judges test what the demo really does.", True), ("rules", "Event rules and judging criteria", "Questions follow the criteria.", False)],
    "certification": [("exam_guide", "Official exam guide or syllabus", "Shows the domains that are tested.", True)],
}
