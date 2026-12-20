"""Build the final SupervisorMatch research paper as DOCX and HTML (-> PDF via Chrome).

Single source of content below; run:  .venv/bin/python paper/build_paper.py
"""
import html
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIG = HERE / "figures"

TITLE = "SupervisorMatch: A Research-Graph Engine for Supervisor Discovery and Academic Mobility Analysis"
META = ["Fundamentals of Big Data Analytics · Final Project Report · Fall 2026", "December 20, 2026",
        "Mubeen Tariq (B04-0923-000025) · Abdullah Imran (B04-0923-000055)"]

# Block types: ("h1"|"h2"|"h3", text) ("p", text) ("ul", [items]) ("ol", [items]) ("eq", text)
# ("table", caption, header, rows, widths) ("fig", file, caption, width_in) ("abstract", text) ("kw", text)
# Inline: **bold**, *italic*
C = []
h1 = lambda t: C.append(("h1", t)); h2 = lambda t: C.append(("h2", t)); h3 = lambda t: C.append(("h3", t))
p = lambda t: C.append(("p", t)); ul = lambda *i: C.append(("ul", list(i))); ol = lambda *i: C.append(("ol", list(i)))
eq = lambda t: C.append(("eq", t))
def table(caption, header, rows, widths=None): C.append(("table", caption, header, rows, widths))
def fig(file, caption, width=6.3): C.append(("fig", file, caption, width))

# ------------------------------------------------------------------------------------ ABSTRACT
C.append(("abstract",
 "Choosing a graduate supervisor is a high-stakes decision that applicants from developing countries usually make "
 "with little information, while the movement of researchers out of Pakistan is widely discussed but rarely measured. "
 "We present SupervisorMatch, an end-to-end big-data system built on the open OpenAlex scholarly graph that (i) ranks "
 "prospective supervisors and labs by the fit and momentum of their current research, and (ii) measures the "
 "international mobility of Pakistan-affiliated researchers. A streaming extractor read a pinned, size-weighted random "
 "sample of 216 of the 1,898 snapshot files (71.1 million works, 15.3% of OpenAlex) directly from Amazon S3 with "
 "nested-column pruning, and an Apache Spark and Delta Lake lakehouse refined it through bronze, silver and gold "
 "layers into 2.36 million computer-science works, 6.05 million authorship rows, 25.5 million citation edges and "
 "profiles for 2.46 million researchers. Abstracts were embedded with sentence encoders, aggregated into "
 "recency-weighted researcher vectors and indexed with FAISS. A two-stage ranker combines semantic fit with "
 "activity, mentorship, regional-collaboration, citation and network signals. On a leakage-free historical "
 "move-prediction benchmark (1,541 early-career researchers, 79,200 candidate supervisors), the ranker retrieves "
 "the researcher's actual future senior collaborator in its top 10 for 6.5% of cases, 3.3 times better than TF-IDF "
 "keyword matching (1.9%) and far above citation-count baselines (0.1%). The mobility analysis identifies 50,310 "
 "international moves, including 959 out of Pakistan, and shows that Pakistan's net flow of computer-science "
 "researchers turned negative after 2020, with China, Saudi Arabia and the United Kingdom as the leading "
 "destinations. Pipeline runtime grew sub-linearly with input size, and all results are served through a FastAPI "
 "backend and an interactive Next.js application."))
C.append(("kw", "big data; lakehouse; Apache Spark; Delta Lake; OpenAlex; expert finding; supervisor recommendation; "
               "sentence embeddings; FAISS; academic mobility; brain drain; Pakistan"))

# ------------------------------------------------------------------------------------ 1 INTRODUCTION
h1("1. Introduction")
p("SupervisorMatch combines a large-scale data pipeline with a researcher ranking engine designed around two goals: "
  "helping prospective graduate students identify potential advisors whose current work aligns with their research "
  "interests, and tracking how researchers affiliated with Pakistani institutions move internationally over time. "
  "Underneath, the system runs on a distributed lakehouse built directly on top of the OpenAlex scholarly graph.")
h2("1.1 Background and context")
p("Picking the right advisor can shape an entire graduate degree, yet most applicants end up relying on word of mouth, "
  "scattered keyword searches across department websites, and a short list of well-known faculty. For students "
  "applying from developing countries like Pakistan, the gap is even sharper because they rarely have access to the "
  "informal academic networks that help applicants elsewhere navigate labs and research groups.")
p("Meanwhile, scholarly publishing data has grown into a massive, openly accessible graph. OpenAlex took over as an "
  "open alternative after the Microsoft Academic Graph was retired, indexing papers, researchers, institutions, topics, "
  "and citation links in one place [1]. Finding people with relevant subject expertise has been an active research "
  "area for well over ten years [2]. Researchers have also used shifts in author affiliations across publications to "
  "map international migration patterns [3], [4], while earlier platforms like ArnetMiner proved that academic expert "
  "search could be built on top of extracted researcher networks [5]. SupervisorMatch pulls these separate ideas "
  "together into a single tool built specifically for graduate applicants.")
h2("1.2 Importance of the problem")
ul("**High personal stakes of a mismatch.** Landing in the wrong lab can easily derail years of a master's or PhD, and "
   "a static faculty webpage rarely gives applicants a clear picture of what a group is actively publishing on today.",
   "**Missing local evidence.** Although bibliometric mobility studies already exist for major research nations and "
   "for India [3], [4], our review of the literature turned up no comparable open, repeatable study focused on Pakistan.",
   "**Value for policy and the research community.** Mapping which countries and universities Pakistani scholars "
   "relocate to lets universities and policymakers debate brain drain versus brain circulation using actual figures "
   "rather than guesswork.")
h2("1.3 Role of big data and data engineering")
p("This task genuinely requires big data tooling rather than a standard desktop script. In terms of sheer size, the "
  "OpenAlex snapshot spans hundreds of millions of entities packaged as hundreds of gigabytes of Parquet files, far "
  "too heavy to process in memory on a personal machine. On top of size, the data is messy and relational: works, "
  "authors, institutions, and topics all need to be linked, and author identities have to be disambiguated because "
  "one name can belong to dozens of scholars while a single researcher can publish under several name variants [6]. "
  "Finally, OpenAlex releases a fresh snapshot every quarter, meaning any serious workflow has to be automated and "
  "repeatable.")
p("Modern data engineering handles these pressures cleanly. Apache Spark provides one distributed runtime for batch "
  "ETL, SQL querying, and machine learning at scale [7]. Pairing it with a lakehouse architecture keeps the data in "
  "open columnar formats like Parquet while adding table-level management, so analytics dashboards and ML models can "
  "read from the same underlying store [8]. Adding a dedicated vector index on top then makes nearest-neighbour "
  "search across millions of researcher profiles fast enough for live user queries.")
h2("1.4 Existing challenges and limitations")
ol("**Noisy metadata.** Because OpenAlex groups author profiles algorithmically, audits comparing it with Scopus and "
   "Web of Science reveal uneven coverage and missing affiliations across regions and fields [9], [10]. Any ranking or "
   "mobility statistic therefore needs strict filtering and transparent caveats.",
   "**Research match does not mean open seats.** Bibliographic records cannot tell you if a professor has funding or "
   "is taking new students this cycle. The engine can score topic alignment and recent output, not lab availability.",
   "**Different target audience.** Most existing expert-finding and reviewer-matching tools were built for conference "
   "program chairs or general enterprise search rather than prospective students comparing labs.",
   "**Weak reproducibility at scale.** One-off analyses built on manual data pulls quickly break or become impossible "
   "to reproduce once the upstream snapshot updates.")
h2("1.5 Research objectives")
ol("**RO1 – Pipeline.** Build a repeatable Apache Spark workflow that ingests the OpenAlex Parquet snapshot through "
   "bronze, silver, and gold lakehouse stages, and measure how execution time scales as data volume grows.",
   "**RO2 – Ranking model.** Create a supervisor-matching ranker that blends semantic similarity across research "
   "profiles with signals for recent publishing activity and collaboration patterns.",
   "**RO3 – Evaluation.** Test the ranker using a historical move-prediction benchmark, comparing its top-10 recall "
   "against standard keyword matching (TF-IDF) and raw citation-count baselines.",
   "**RO4 – Mobility analysis.** Measure international movement among Pakistan-affiliated scholars from their "
   "publication affiliation timelines, applying explicit data-quality filters.",
   "**RO5 – Serving layer.** Deliver the gold-layer outputs through a fast backend API paired with a straightforward "
   "web frontend.")
h2("1.6 Scope and significance")
p("We narrow the scope to computer science and artificial intelligence publications drawn from a single pinned "
  "OpenAlex release. English-language works from 2015 onward that include abstracts are used for semantic matching, "
  "while all computer-science works from 2000 onward are retained for career and mobility timelines. The system "
  "deliberately avoids predicting admissions outcomes, funding status, researcher nationality, or individual "
  "academic quality; it focuses strictly on research fit and recent publishing momentum.")
p("Overall, the project offers both a working engineering template and empirical evidence: a reusable lakehouse "
  "workflow for scholarly graphs, an objective benchmark against simple baselines, and an open dataset on Pakistani "
  "academic mobility. Because nothing in the pipeline is hardcoded to one discipline or country, the same setup can "
  "easily be adapted elsewhere.")
h2("1.7 Contributions")
p("Relative to the gaps identified in Section 2.8, this report contributes:")
ol("A laptop-feasible yet cluster-ready lakehouse over the OpenAlex Parquet snapshot, including a streaming bronze "
   "extractor that downloads only 44.6% of the bytes of each file through nested-column pruning and samples files in "
   "a seeded, size-weighted random order (Section 4.1).",
   "An applicant-facing two-stage supervisor ranker with eight interpretable features and per-result explanations "
   "(Section 3.8, 4.5).",
   "The first, to our knowledge, move-prediction benchmark for supervisor recommendation, with strict chronological "
   "splits, bootstrap confidence intervals and author-quality ablations (Section 5.2).",
   "An open, sensitivity-tested measurement of the international mobility of Pakistan-affiliated computer-science "
   "researchers at country and institution level (Section 5.4).",
   "A documented scalability benchmark and a working end-user application (Sections 5.5 and 4.7).")

# ------------------------------------------------------------------------------------ 2 LITERATURE
h1("2. Literature Review")
p("The review below examines 21 papers organized into six themes: scholarly data platforms, expertise search and "
  "matching, advisor-advisee mining, document embeddings and vector indexing, researcher mobility, and core data "
  "engineering systems. After summarizing each group, Table 1 contrasts them side by side, and Section 2.8 lays out "
  "the open gaps this project addresses.")
h2("2.1 Scholarly data infrastructures")
p("**OpenAlex [1]** was introduced as an open replacement for the retired Microsoft Academic Graph. It structures "
  "works, authors, venues, institutions, and concepts into a heterogeneous directed graph backed by persistent IDs, "
  "and because the full snapshot is openly distributed, it serves as the core dataset for our pipeline.")
p("**Microsoft Academic Graph (MAG) [11]** documented the schema of an earlier heterogeneous scholarly graph assembled "
  "by automated agents crawling academic publications online. Released under an open data license, it demonstrated "
  "how large academic graphs could power search, recommendation, and bibliometric analysis.")
p("**S2ORC [12]** compiles 81.1 million English-language research papers complete with metadata, abstracts, and "
  "linked citations, along with parsed full text for 8.1 million open-access articles pulled from multiple publishers "
  "and repositories into a unified machine-readable format.")
p("**Alperin et al. [9]** benchmarked OpenAlex directly against Scopus, looking at document-type coverage, author "
  "affiliation countries, references, and citation counts to see whether bibliometric studies reach similar "
  "conclusions on both datasets.")
p("**Culbert et al. [10]** examined reference coverage alongside key metadata such as abstracts and ORCIDs across "
  "OpenAlex, Web of Science, and Scopus using a deduplicated overlap of 16,788,282 recent papers, finding that "
  "OpenAlex matches proprietary indexes closely on reference counts.")
h2("2.2 Expertise retrieval and matching")
p("**Balog et al. [2]** provided a foundational survey of expertise retrieval, separating expert finding from expert "
  "profiling, organizing existing techniques into five core families, and outlining both practical engineering "
  "hurdles and open limitations.")
p("**ArnetMiner [5]** harvested researcher profiles from the open web, linked them with digital library records, "
  "handled author name collisions probabilistically, and jointly modeled paper, author, and venue topics, ultimately "
  "indexing 448,470 researchers for academic expert search.")
p("**The Toronto Paper Matching System (TPMS) [13]** automated reviewer assignment for academic conferences. "
  "Originally rolled out for NIPS 2010 and later wired into the Conference Management Toolkit, it became standard "
  "across major ML and computer vision venues; the paper details its scoring models and evaluation setup.")
p("**Charlin, Zemel, and Boutilier [14]** modeled reviewer-to-paper assignment as an integer programming problem, "
  "exploring multiple formulations and showing how learned affinity scores interact with reviewer workload "
  "constraints.")
h2("2.3 Advisor-advisee relationship mining")
p("**Wang et al. [15]** used a time-constrained probabilistic factor graph over a computer science co-authorship "
  "network to detect probable advisor-advisee pairs, achieving 80 to 90 percent accuracy and lifting downstream "
  "expert-finding performance by 4.09 percent in NDCG@5.")
p("**Shifu2 [16]** tackled advisor-advisee detection through network representation learning, mapping both nodes and "
  "edges into low-dimensional vectors to classify mentorship ties.")
h2("2.4 Representation learning and vector search")
p("**SPECTER [17]** pretrains a Transformer using citation links so that papers citing one another land close "
  "together in vector space. It works out of the box without task-specific fine-tuning, handles brand-new uncited "
  "papers, and was validated across the seven document-level tasks in SciDocs.")
p("**Sentence-BERT [18]** modifies standard BERT with siamese and triplet network architectures so sentence embeddings "
  "can be compared directly via cosine similarity, shrinking large-scale similarity search from roughly 65 hours with "
  "vanilla BERT down to about 5 seconds.")
p("**FAISS [19]** is a GPU-accelerated library built for fast similarity search over massive vector collections. "
  "Supporting exact, approximate, and product-quantized search, it delivers nearest-neighbour queries around 8.5 "
  "times faster than earlier GPU benchmarks.")
h2("2.5 Scholar mobility")
p("**Akbaritabar, Theile, and Zagheni [3]** tracked bilateral researcher migration across 210 countries between 1998 "
  "and 2020 using 2023 snapshots of OpenAlex and Scopus, defining a move as a shift in a scholar's modal affiliation "
  "country. While overall scholar counts aligned closely (Kendall's tau of 0.87), mobile scholar shares diverged more "
  "sharply (0.52), and the authors flagged that OpenAlex author ID accuracy remains under-tested.")
p("**Siraj et al. [4]** pieced together multi-year affiliation trajectories for 157,470 India-affiliated scholars in "
  "OpenAlex, grouping them into distinct mobility paths to examine how relocation correlates with career progression.")
p("**Subbotin and Aref [20]** analyzed more than 2.4 million Scopus papers authored by Russia-affiliated researchers "
  "from 1996 to 2020, inferring migration from country-level affiliation shifts and concluding that the patterns look "
  "more like brain circulation than one-way brain drain.")
h2("2.6 Data engineering foundations")
p("**Ferreira et al. [6]** reviewed automated author name disambiguation, classifying methods by the evidence they draw "
  "on and whether they rely on grouping or assignment, while surveying representative algorithms.")
p("**Apache Spark [7]** introduced a unified distributed computing engine centered on resilient distributed datasets "
  "(RDDs), allowing SQL analytics, machine learning, and graph processing to share the same underlying data.")
p("**The Lakehouse architecture [8]** made the case for unified platforms built directly on open file formats like "
  "Parquet with native ML support, demonstrating TPC-DS query performance on par with proprietary cloud data "
  "warehouses.")
p("**Delta Lake [21]** brings ACID transactions to cloud object storage via a Parquet-compacted transaction log, "
  "unlocking time-travel queries and faster metadata handling while remaining readable across Spark, Hive, Presto, "
  "and Redshift.")
h2("2.7 Comparison of approaches")
p("Table 1 summarizes these 21 studies across their core methods, datasets or tooling, and the specific gaps that keep "
  "any single one from solving our problem on its own.")
table("Table 1. Side-by-side comparison of the reviewed literature.",
      ["Ref", "Study (Year)", "Core Approach", "Data & Tooling", "Gap Relative to This Project"],
      [["[1]", "OpenAlex (2022)", "Open heterogeneous scholarly graph", "Works, authors, institutions, venues, concepts; public snapshot", "Provides raw data only; automated author clustering contains merge/split errors"],
       ["[11]", "Microsoft Academic Graph (2020)", "Agent-built heterogeneous academic graph", "Open data license; analytics and search workflows", "Retired and replaced by OpenAlex"],
       ["[12]", "S2ORC (2020)", "Large-scale paper corpus aggregation", "81.1M papers; 8.1M with parsed full text", "Document-focused; limited to English works with abstracts or full text"],
       ["[9]", "Alperin et al. (2024)", "Cross-database coverage audit vs. Scopus", "OpenAlex snapshot compared with Scopus", "Evaluates metadata coverage; includes no ranking engine"],
       ["[10]", "Culbert et al. (2024)", "Metadata and reference comparison", "16.8M overlapping works across OpenAlex, WoS, and Scopus", "Benchmarks data quality; builds no matching pipeline"],
       ["[2]", "Balog et al. (2012)", "Expertise retrieval literature survey", "Methodological taxonomy", "Written prior to Transformer-based document embeddings"],
       ["[5]", "ArnetMiner (2008)", "Web profile mining, topic modeling, disambiguation", "448,470 researcher profiles extracted from the web", "Not tailored to graduate applicants; predates dense neural embeddings"],
       ["[13]", "TPMS (2013)", "Learned reviewer-paper affinity scoring", "Integrated with Conference Management Toolkit", "Tailored to conference peer review rather than open student search"],
       ["[14]", "Charlin et al. (2011)", "Integer programming for paper matching", "Conference submission datasets", "Relies on reviewer load caps; not built over an open scholarly graph"],
       ["[15]", "Wang et al. (2010)", "Time-constrained probabilistic factor graph", "Computer science co-authorship graph", "Detects past mentorship ties rather than ranking labs for applicants"],
       ["[16]", "Shifu2 (2020)", "Graph representation learning", "Academic co-author networks", "Classifies advisor-advisee links without applicant-facing ranking"],
       ["[17]", "SPECTER (2020)", "Citation-informed Transformer embeddings", "Evaluated on SciDocs benchmark", "Produces paper-level vectors that still require author-level aggregation"],
       ["[18]", "Sentence-BERT (2019)", "Siamese Transformer sentence embeddings", "General-domain text similarity tasks", "Not domain-adapted to scholarly graphs or citations"],
       ["[19]", "FAISS (2021)", "GPU k-selection and product quantization", "Open-source GPU vector search library", "Serves as an indexing component; requires an end-to-end data pipeline"],
       ["[3]", "Akbaritabar et al. (2024)", "Modal affiliation-country migration tracking", "Scopus and OpenAlex covering 210 countries", "Aggregates at country level; notes OpenAlex author IDs need validation"],
       ["[4]", "Siraj et al. (2025)", "Longitudinal affiliation trajectory analysis", "OpenAlex data on 157,470 India-affiliated scholars", "Covers India exclusively; does not rank supervisors"],
       ["[20]", "Subbotin & Aref (2021)", "Discipline-level affiliation country shifts", "2.4M Scopus publications", "Focuses solely on Russia and depends on proprietary Scopus data"],
       ["[6]", "Ferreira et al. (2012)", "Author name disambiguation taxonomy", "Survey of clustering and assignment methods", "Predates modern graph neural networks and dense embeddings"],
       ["[7]", "Apache Spark (2016)", "Unified distributed engine over RDDs", "SQL, MLlib, and GraphX libraries", "General-purpose compute framework, not domain-specific"],
       ["[8]", "Lakehouse (2021)", "Open-format unified analytics architecture", "Parquet storage evaluated on TPC-DS", "Architectural blueprint without a scholarly graph implementation"],
       ["[21]", "Delta Lake (2020)", "ACID table layer on cloud object storage", "Parquet transaction log; Spark, Hive, Presto, Redshift", "General storage engine, not tailored to bibliometric data"]],
      [0.4, 1.0, 1.35, 1.6, 1.95])
p("Looking across the table, these works sit in distinct silos that seldom intersect. Infrastructure studies [1], "
  "[11], [12] provide the underlying scholarly data. Expert-matching and mentorship papers [2], [5], [13]–[16] rank "
  "researchers or infer links, but mostly lean on older topic models, factor graphs, or classical graph features. "
  "Representation and search papers [17]–[19] deliver dense embeddings and rapid vector lookup, while mobility studies "
  "[3], [4], [20] measure institutional moves without building discovery tools. Finally, the systems literature "
  "[6]–[8], [21] supplies the distributed engineering blueprint.")
h2("2.8 Research gaps and limitations")
ol("**Lack of an applicant-focused ranker on open data.** None of the reviewed work brings together semantic profile "
   "matching, recent activity, and collaboration cues to recommend supervisors to prospective students over an open "
   "scholarly graph.",
   "**Absence of move-prediction testing.** Existing expert-search and reviewer-matching studies rely on conference "
   "assignments or manual relevance labels. None evaluates a ranker by checking whether it can recover actual "
   "student-to-supervisor transitions using only pre-move publications.",
   "**Unchecked author-ID noise in mobility pipelines.** Prior work warns that OpenAlex author IDs have not been "
   "thoroughly audited [3], and cross-database checks confirm uneven metadata coverage [9], [10]. Any credible "
   "mobility analysis has to incorporate explicit quality filters and test how sensitive results are to them.",
   "**Missing granular data on Pakistan.** Existing mobility papers either aggregate globally at the country level "
   "[3] or zoom in on India [4] and Russia [20], leaving Pakistani institutional flows largely unexamined.",
   "**Limited pipeline transparency and benchmarking.** Very few scholarly analytics papers document their exact "
   "data-engineering architecture or scaling behavior. SupervisorMatch reports both its lakehouse design and its "
   "runtime benchmarks.")

# ------------------------------------------------------------------------------------ 3 METHODOLOGY
h1("3. Research Methodology")
p("Our methodology followed a build-and-benchmark cycle: we constructed a multi-layer lakehouse pipeline over the "
  "OpenAlex snapshot, generated researcher embeddings and mobility tables, and then validated the ranking engine "
  "against simpler baselines through a historical move-prediction test.")
h2("3.1 Overall research and development approach")
p("Implementation ran across five connected stages, where each step feeds cleanly into the next:")
ol("**Snapshot acquisition and pinning.** We pinned the OpenAlex release of 14 October 2026 and stored its file "
   "manifest so every downstream number stays reproducible.",
   "**Filtering and integration.** We narrowed the corpus to computer science, scrubbed noisy records, and joined "
   "works, authors, institutions, and topics into a clean silver layer.",
   "**Feature engineering.** We generated abstract embeddings, aggregated researcher vectors, computed recent activity "
   "and collaboration metrics, and built affiliation mobility tables in the gold layer.",
   "**Ranking and validation.** We scored candidate supervisors and evaluated the ranker against baselines via the "
   "move-prediction benchmark.",
   "**Serving and scaling benchmarks.** We exposed the gold tables through a backend API and web interface and "
   "profiled how pipeline runtime behaves under increasing data loads.")
h2("3.2 Data sources and data types")
p("Everything flows from the OpenAlex snapshot. OpenAlex documentation describes the full release as roughly 626 "
  "million records across about 770 GB of compressed Parquet files [22]; the pinned works entity alone contains "
  "464,765,485 works in 1,898 Parquet files (744.0 GB). From each work we use its identifiers, publication year and "
  "type, language, citation counts, the four-level topic hierarchy (domain, field, subfield, topic) [22], the nested "
  "authorship list with author positions and institutions, the reference list, and the abstract. A supplementary "
  "pull from the OpenAlex API (30,487 works after deduplication) added complete publication histories of the 800 most "
  "active Pakistan-linked authors, because a file sample alone captures only fragments of individual careers.")
table("Table 2. Data categories used by SupervisorMatch.",
      ["Data Category", "Examples in OpenAlex", "Role in SupervisorMatch"],
      [["Structured", "Work/author IDs, publication year, institution country codes", "Scope filtering, table joins, and migration detection"],
       ["Semi-structured", "Nested authorship arrays with author positions and affiliations", "Flattened into the author-work-institution table"],
       ["Text", "Paper abstracts encoded as inverted indexes", "Reconstructed and embedded for semantic matching"],
       ["Graph", "Co-authorship links and outgoing citation lists", "Collaboration metrics and network structure"],
       ["Temporal", "Year-by-year institutional affiliations per researcher", "Longitudinal mobility timelines"]],
      [1.3, 2.6, 2.4])
h2("3.3 Data collection")
p("OpenAlex hosts the snapshot publicly on Amazon S3 (s3://openalex) with no account required [22]. The proposal "
  "assumed a cloud cluster in the bucket's region; the implementation instead had to run on an Apple M1 laptop with "
  "8 GB of RAM and roughly 3 MB/s of bandwidth to S3, at which downloading the full 744 GB would take about 60 hours. "
  "We therefore streamed a sample: files were visited in a seeded (seed 42), size-weighted random order using the "
  "Efraimidis–Spirakis method [26], so that every work has approximately equal inclusion probability and any prefix "
  "of the processed files is itself a random sample. Each file was read directly from S3 with nested-column pruning "
  "and a computer-science predicate (Section 4.1), and no raw file was stored. Within a 4.5-hour budget the extractor "
  "processed 216 files containing 71,099,277 works (15.3% of all works). The identical code path runs over all files "
  "on a cluster (a Databricks notebook is provided).")
h2("3.4 Data cleaning and preprocessing")
ul("**Domain and year filtering.** We retained works whose primary topic belongs to the Computer Science field "
   "(which includes Artificial Intelligence as a subfield), published between 2000 and 2026; works from 2015 onward "
   "form the matching scope.",
   "**Type and retraction filtering.** Retracted works and non-research types (paratext, errata, editorials, letters, "
   "peer reviews) were removed.",
   "**Rebuilding plain-text abstracts.** Each abstract was reconstructed by sorting tokens by their stored index "
   "positions, using Spark SQL higher-order functions rather than Python user-defined functions, and irregular "
   "whitespace and markup were cleaned.",
   "**Scope flags.** A work is *in scope* for embedding if it is from 2015 or later, is in English, and has an abstract "
   "of at least 200 characters (64.5% of silver works have such an abstract; 720,823 are in scope).",
   "**Author-profile filtering.** Over-merged OpenAlex profiles were flagged when a profile has more than 60 "
   "computer-science works in a single year (implausible productivity) or affiliations in more than three countries in "
   "the same year. 1,153 profiles (0.05%) were flagged. The ORCID-conflict rule from the proposal was not applied "
   "because the observed-ORCID field was not extracted in the bronze layer (Section 7). Every downstream result is "
   "reported with and without this filter.",
   "**Deduplication.** Works were deduplicated on their persistent identifier, preferring the pinned snapshot record "
   "over the API copy; authorship rows were deduplicated on (work, author, institution).",
   "**Standardizing affiliations.** We relied on canonical institution IDs and upper-cased ISO country codes rather "
   "than raw affiliation strings.")
h2("3.5 Data integration and transformation")
ul("**Flattened authorship table.** Authorship arrays were unnested so each row captures one work, author, authorship "
   "position, corresponding-author flag, institution, country, and publication year.",
   "**Co-authorship and citation edges.** Co-author links were derived from shared publications (works with more than "
   "30 authors were excluded to avoid quadratic blow-up), and citation edges from each work's reference list.",
   "**Affiliation timelines and migration events.** Following [3], each author was assigned a modal affiliation "
   "country per active year. Consecutive years in the same country form a *run*; years without publications are "
   "bridged, and the gap length before each move is kept. A change between runs is a move, counted only when the new "
   "run persists for at least *k* active years (k = 2 by default; k = 1 and 3 for sensitivity). Researchers with any "
   "Pakistani affiliation are classified as having stayed, left, left and returned, or joined from abroad.",
   "**Dense research embeddings.** Abstracts (title plus abstract, truncated to 256 tokens) were encoded with a "
   "general-purpose sentence encoder, all-MiniLM-L6-v2 [18], [24] (384 dimensions), and benchmarked against the "
   "citation-informed SPECTER encoder [17] (768 dimensions). Each researcher's profile vector is a recency-weighted "
   "average of their paper vectors from the previous five years, with a two-year half-life (Equation 2).",
   "**Activity and collaboration indicators.** For each researcher we computed recent output, h-index within the "
   "dataset, topic shift between two five-year windows, the number of distinct recent co-authors based in the "
   "applicant's region, and the share of their recent senior-author papers whose first author is early-career, the "
   "latter as a proxy for active student supervision inspired by advisor-advisee mining [15].")
h2("3.6 Data engineering architecture and workflow")
p("Following the open-format lakehouse blueprint [8], the pipeline is organized into three Delta Lake storage layers "
  "feeding a serving stack (Figure 1). Raw records flow from the OpenAlex snapshot through bronze, silver, and gold "
  "layers before branching out to three consumers: the offline evaluation harness, ad hoc analytics, and the FAISS "
  "vector index powering the API and web frontend. Every gold table is computed *as of* a cutoff year using only works "
  "published before it, which lets the same code produce the live index (all data) and the leakage-free evaluation "
  "snapshots (cutoffs 2020 and 2023).")
fig("fig1_architecture.png", "Figure 1. System architecture and data flow across the bronze, silver and gold layers and the serving stack.")
h2("3.7 Technologies and tools")
table("Table 3. Technologies used in each architecture layer.",
      ["Architecture Layer", "Selected Tooling", "Purpose"],
      [["Bronze extraction", "Python, PyArrow S3 filesystem", "Streaming, column-pruned, predicate-filtered reads of snapshot Parquet"],
       ["Storage", "Parquet + Delta Lake 4.5 [21]", "Columnar open storage, ACID writes, versioning, time travel"],
       ["Distributed processing", "Apache Spark 4.3 via PySpark [7]", "Large-scale filtering, joins, window functions, feature pipelines"],
       ["Text embeddings", "all-MiniLM-L6-v2 [24] and SPECTER [17] (sentence-transformers)", "Dense semantic vectors from abstracts (Apple GPU)"],
       ["Vector indexing", "FAISS HNSW [19], [25]", "Low-latency nearest-neighbour lookup over researcher profiles"],
       ["Learning to rank", "scikit-learn HistGradientBoosting [27]", "Learned re-ranker over engineered features"],
       ["Orchestration", "Pipeline DAG runner + Prefect 3 flow", "Ordered, logged, repeatable quarterly refreshes"],
       ["Application serving", "FastAPI + DuckDB; Next.js 16, React 19, Recharts, d3", "Ranking/mobility API and interactive web UI"],
       ["Ad hoc analytics", "Spark SQL, DuckDB, delta-rs, Jupyter", "Exploratory SQL, notebooks, Delta time travel"]],
      [1.5, 2.3, 2.5])
h2("3.8 Ranking model and evaluation design")
p("For any applicant query *q* (free text, the applicant's own papers, or both), each candidate supervisor *a* is "
  "scored by combining the engineered features from Section 3.5. The proposal's linear score")
eq("score(a | q) = w1·cos(v_a, v_q) + w2·A_a + w3·C_a + w4·E_a        (1)")
p("was implemented and extended with four further features: impact (dataset h-index), recency (still publishing in "
  "the last two years), cites (the applicant's references authored by *a*) and network (co-authorship proximity of *a* "
  "to the applicant's co-authors). A, C and impact are percentile ranks over the candidate pool so that all features "
  "lie in [0, 1]; E is the early-career share scaled by min(1, senior papers / 5) to discount tiny samples. The profile "
  "vector of researcher *a* at cutoff *T* is")
eq("v_a = normalise( Σ_w 0.5^((T − 1 − year_w) / 2) · v_w ),  over a's in-scope works with T − 5 ≤ year_w < T        (2)")
p("Ranking runs in two stages: a retrieval stage takes the nearest researchers by cosine similarity (FAISS in "
  "production, exact search in evaluation) together with researchers the applicant cites or is two hops from in the "
  "co-author graph, and a re-ranking stage scores this pool with Equation (1) or with a gradient-boosted classifier "
  "trained on the same features [27]. A candidate supervisor must have at least two works in the previous five years "
  "and at least one recent senior-author (last-position) work; the applicant and their existing co-authors are never "
  "recommended.")
p("**Move-prediction benchmark.** For a cutoff year *T*, a *student* is a researcher whose first work appeared in the "
  "six years before *T* and who has at least one in-scope first-author work before *T*. Their *target* is any senior "
  "(last) author on one of the student's first-author works in [T, T+2] that was written from a different institution "
  "than the student's pre-*T* institution, with whom the student had never co-authored before *T*. Using only pre-*T* "
  "data, the system must retrieve the target. Weights were tuned by random search (400 trials, maximizing MRR) and the "
  "boosted model was trained on the *T* = 2020 cohort; all reported numbers come from the *T* = 2023 cohort only. We "
  "report Recall@10, Recall@50, mean reciprocal rank (MRR) and nDCG@10 with 95% bootstrap confidence intervals (1,000 "
  "resamples) [28], for the full cohort and the Pakistan-linked subset, with and without the author-quality filter. "
  "Baselines are TF-IDF keyword matching over researchers' recent abstracts, global citation count, and citation count "
  "within the student's main subfield. The original plan restricted the cohort to Pakistan-affiliated students; "
  "because that subset is small (99 test students), the benchmark was run on all students and the Pakistan-linked "
  "subset is reported separately.")
h2("3.9 Making processed data available for analytics")
ul("**Gold-layer tables.** Delta tables store researcher features, topics, co-authorship edges, work-author links, "
   "institution trajectories, topic trends, mobility runs and moves, and evaluation cohorts, queryable from Spark SQL, "
   "DuckDB and notebooks.",
   "**Mobility summaries.** Pre-aggregated tables by country pair, year, institution, career stage and subfield, for "
   "every persistence rule with and without the quality filter, drive the mobility dashboard.",
   "**Vector index.** The FAISS HNSW index over 102,831 candidate-supervisor vectors is regenerated from the gold layer "
   "on each refresh; embeddings are incremental, so only new works are encoded.",
   "**Application API.** A FastAPI service with DuckDB over a read-only Parquet serving snapshot is the sole data "
   "gateway for the web frontend.")
h2("3.10 Scalability benchmark and validity")
p("To profile scalability, we executed the silver and gold Spark jobs on the first 10, 25, 50 and 100 percent of the "
  "bronze files (each prefix being a random sample), recording wall time per layer and shuffle volume from Spark's "
  "status API, and repeated the full run with 16, 64 and 200 shuffle partitions. All inputs come strictly from public "
  "bibliographic metadata. Outputs are framed as indicators of topic alignment and recent activity, never as "
  "judgments of a scholar's overall merit, and every quality filter is documented together with its quantitative "
  "impact.")

# ------------------------------------------------------------------------------------ 4 IMPLEMENTATION
h1("4. Implementation")
h2("4.1 Bronze: streaming extraction from S3")
p("The extractor opens each snapshot file through PyArrow's anonymous S3 filesystem and reads it row group by row "
  "group (about 48,000 rows each), which keeps memory near 1–2 GB. Because Parquet stores every nested leaf as a "
  "separate column chunk, only the needed leaves are fetched (identifiers, year, language, type, citations, topic "
  "hierarchy, five authorship leaves, four institution leaves, references and the abstract), while large unused "
  "columns such as concepts, keywords, locations and raw affiliation strings are skipped. Rows are then filtered to "
  "the Computer Science field and written as compressed Parquet. Three files are processed in parallel and every "
  "finished file is logged, so the run can resume after interruption. Across the 216 files the extractor fetched "
  "49.2 GB of the 110.4 GB of compressed data (44.6%) and kept 2,759,842 computer-science works (3.9% of the works "
  "scanned).")
h2("4.2 Silver: cleaning and integration in Spark")
p("Spark unions the snapshot bronze with the API source onto one schema, deduplicates on work identifiers with a "
  "window function, applies the filters of Section 3.4, rebuilds abstracts, flattens authorships, explodes reference "
  "lists into citation edges, and computes the author-quality signals. Tables are written to Delta Lake and the "
  "authorship and works tables are partitioned by year. On the 8 GB laptop, a first run with eight concurrent tasks "
  "and a 4 GB driver failed with a Java heap out-of-memory error; limiting Spark to four concurrent tasks, reducing "
  "input splits to 32 MB, raising the driver heap to 5 GB and persisting the wide intermediate table to disk instead "
  "of memory resolved it.")
h2("4.3 Gold: features, graphs and mobility")
p("The gold job computes, for each cutoff, the researcher features of Section 3.5 using grouped aggregations and "
  "window functions (current affiliation, h-index), a self-join for co-authorship edges, cosine-based topic shift, "
  "and early-career shares by joining senior-author and first-author rows. The mobility job derives modal countries "
  "per author-year, groups consecutive years into runs with a cumulative-sum window (a gaps-and-islands pattern), "
  "derives moves with origin and destination institutions, career age and main subfield, and exports aggregates for "
  "six sensitivity variants. Evaluation cohorts are extracted in Spark with the rules of Section 3.8.")
h2("4.4 Embeddings and vector index")
p("MiniLM encoded all 720,823 in-scope abstracts on the laptop's GPU (Apple Metal) at about 125–180 works per "
  "second, stored as half-precision shards with an identifier file. SPECTER, roughly seven times slower (16–25 works "
  "per second), encoded the 242,270 works needed by the benchmark. Researcher vectors for all researchers are "
  "produced by a single sparse matrix product between a recency-weighted author-by-work matrix and the work-embedding "
  "matrix, and the 102,831 candidate supervisors are indexed with FAISS HNSW (M = 32).")
h2("4.5 Ranking service")
p("At query time the API embeds the applicant's text with MiniLM (and, if the applicant selects their own OpenAlex "
  "profile, averages in a recency-weighted vector of their papers and computes network features), retrieves 2,000 "
  "neighbours from FAISS plus graph neighbours, applies filters (countries, minimum activity, mentees), and re-scores "
  "with the selected weight preset. Each result carries its per-feature contributions and the three of the "
  "researcher's papers most similar to the query as evidence. A *labs* view aggregates matching researchers by "
  "institution (sum of the top three scores).")
h2("4.6 Orchestration, analytics and testing")
p("A pipeline runner executes the stages silver → gold → as-of gold → mobility → cohorts → embeddings → serving "
  "export → evaluation in dependency order, logging duration, status and output counts for each stage. A Prefect flow "
  "wraps the same stages for scheduled quarterly refreshes, and Delta versioning keeps earlier refreshes queryable. A "
  "Jupyter notebook demonstrates DuckDB analytics over the serving layer and Delta time travel, and a second notebook "
  "runs the silver, gold and mobility code over the complete snapshot on a Databricks cluster. Nine automated "
  "end-to-end tests build a miniature lakehouse from synthetic data and verify abstract reconstruction, identifier "
  "uniqueness, the absence of future leakage in as-of tables, feature ranges, cohort correctness, detection of planted "
  "moves, ranking behaviour and every API endpoint; all pass.")
h2("4.7 Web application")
p("The Next.js frontend offers eight pages: a home page with live data-scale statistics; the supervisor matcher with "
  "free-text or profile-based queries, five ranking presets (balanced, pure topic fit, mentorship-focused, "
  "Pakistan-friendly, established labs), adjustable weights, country and activity filters, colour-coded score "
  "breakdowns, evidence papers, side-by-side comparison, a labs view and CSV export (Figure 8); researcher profiles "
  "with activity charts, career path, detected moves, an interactive co-authorship network, topics, similar "
  "researchers and an outreach-email draft (Figure 10); institution pages with lab trajectories and talent flows; the "
  "mobility observatory with a world choropleth, yearly flows, a Sankey diagram from Pakistani universities to "
  "destination countries, career-stage and subfield breakdowns and a sensitivity panel, explorable for any country "
  "(Figure 9); topic trends; a browser-stored shortlist with outreach status; and a methodology page that presents the "
  "lineage, benchmark and scaling results.")

# ------------------------------------------------------------------------------------ 5 RESULTS
h1("5. Results")
h2("5.1 Data volumes across the lakehouse")
p("Table 4 and Figure 2 trace the data from the pinned snapshot to the serving index. The silver layer holds 2,361,907 "
  "computer-science works (2,331,420 from the snapshot sample and 30,487 from the API histories), linked to 2,455,180 "
  "researchers through 6.05 million authorship rows and 25.5 million citation edges.")
table("Table 4. Row counts per layer.",
      ["Layer / table", "Rows"],
      [["Pinned snapshot works (1,898 files, 744.0 GB)", "464,765,485"],
       ["Works scanned from 216 streamed files", "71,099,277"],
       ["Bronze: computer-science works", "2,759,842"],
       ["Silver: works (deduplicated, filtered, + API histories)", "2,361,907"],
       ["Silver: authorship rows", "6,050,234"],
       ["Silver: citation edges", "25,506,972"],
       ["Gold: researchers profiled (all data)", "2,455,180"],
       ["Gold: rankable candidates (all data / as of 2023 / as of 2020)", "117,862 / 88,949 / 76,886"],
       ["In-scope works embedded with MiniLM", "720,823"],
       ["Candidate supervisors in the FAISS index", "102,831"],
       ["International moves detected (persistence ≥ 2 years)", "50,310"]],
      [4.6, 1.7])
fig("fig2_lineage.png", "Figure 2. Data lineage from the pinned snapshot to the serving index (log scale).", 5.8)
h2("5.2 Supervisor ranking: move-prediction benchmark")
p("The 2020 and 2023 cohorts contained 2,726 and 4,022 students. After requiring that at least one target is a "
  "rankable candidate and that the student has an embedded pre-cutoff profile, 1,175 validation and 1,541 test "
  "students remained (99 of them Pakistan-linked), ranked against 79,200 candidates. Table 5 and Figure 3 report the "
  "quality-filtered test results.")
table("Table 5. Move-prediction results on the 2023 test cohort (n = 1,541, quality filter on). Brackets: 95% bootstrap CI.",
      ["Method", "Recall@10", "Recall@50", "MRR", "nDCG@10"],
      [["Retrieval pool (upper bound, 1,000 candidates)", "31.4%", "–", "–", "–"],
       ["SupervisorMatch, gradient-boosted re-ranker", "**6.5%** [5.3–7.8]", "**12.8%**", "**0.030**", "**0.035**"],
       ["SupervisorMatch, linear (weights tuned on 2020)", "5.8% [4.7–6.9]", "11.3%", "0.029", "0.033"],
       ["SupervisorMatch, linear (default weights)", "4.8% [3.8–5.8]", "9.6%", "0.024", "0.027"],
       ["Dense MiniLM similarity only", "3.0% [2.2–3.9]", "7.1%", "0.012", "0.014"],
       ["TF-IDF keyword matching", "1.9% [1.3–2.7]", "7.2%", "0.008", "0.008"],
       ["Citation count within student's subfield", "0.1% [0.0–0.3]", "2.1%", "0.002", "0.001"],
       ["Citation count (global)", "0.1% [0.0–0.2]", "1.2%", "0.001", "0.000"],
       ["Random ranking (expected)", "0.013%", "0.06%", "–", "–"]],
      [2.9, 1.25, 0.75, 0.6, 0.7])
fig("fig3_benchmark.png", "Figure 3. Recall@10 on the 2023 test cohort with 95% bootstrap confidence intervals.", 6.0)
p("The full ranker retrieves the true future senior collaborator in its top 10 for 6.5% of students, 3.3 times the "
  "rate of TF-IDF keyword matching and about 500 times the random expectation; its MRR (0.030) is 3.8 times that of "
  "TF-IDF. The confidence intervals of the SupervisorMatch variants do not overlap with those of TF-IDF or the "
  "citation baselines. Dense similarity alone already beats keyword matching (3.0% vs 1.9%), and adding the activity, "
  "mentorship, regional, citation and network features doubles it. Citation-count ranking, the strategy of simply "
  "contacting the most prominent researchers, essentially never finds the right person.")
p("**Pakistan-linked students.** On the 99 Pakistan-linked test students, both the boosted and the tuned linear ranker "
  "reach 7.1% Recall@10 (MRR 0.036 and 0.033), while TF-IDF and both citation baselines retrieve none of the targets "
  "in their top 10 (MRR 0.004 or lower). The subset is small, so these figures carry wide uncertainty, but the "
  "direction matches the full cohort.")
p("**Effect of the author-quality filter.** Without the filter the test cohort grows to 1,607 students and the boosted "
  "ranker scores 5.9% Recall@10 (MRR 0.031) against 1.8% for TF-IDF; the relative ordering of all methods is "
  "unchanged, indicating that the conclusions are robust to the disambiguation noise targeted by the filter.")
p("**What drives the ranking.** Weights tuned on the 2020 cohort were fit 1.00, network 0.39, cites 0.36, recency "
  "0.32, activity 0.23, impact 0.21, regional ties 0.15 and mentorship 0.05. Permutation importance of the boosted "
  "model ranks network proximity first, followed by citation affinity, topic fit, impact, mentorship, activity, "
  "recency and regional ties. Semantic fit therefore defines *who is relevant*, while collaboration-graph signals best "
  "predict *who a student actually ends up working with*.")
h2("5.3 Encoder comparison")
p("Both encoders were evaluated on the same 1,541 students and 79,200 candidates (Table 6). The citation-informed "
  "SPECTER encoder placed slightly more true targets in the retrieval pool, but MiniLM produced better rankings both "
  "on its own and after re-ranking, while being about seven times faster on our hardware. MiniLM therefore powers the "
  "live index.")
table("Table 6. MiniLM versus SPECTER on the 2023 test cohort (quality filter on).",
      ["Metric", "MiniLM (384-d)", "SPECTER (768-d)"],
      [["Retrieval pool recall (1,000 candidates)", "31.4%", "31.7%"],
       ["Dense similarity only: Recall@10 / MRR", "3.0% / 0.012", "1.6% / 0.008"],
       ["Linear tuned: Recall@10 / MRR", "5.8% / 0.029", "5.2% / 0.028"],
       ["Gradient-boosted: Recall@10 / MRR", "6.5% / 0.030", "5.5% / 0.028"],
       ["Encoding throughput on Apple M1", "≈125–180 works/s", "≈16–25 works/s"]],
      [3.0, 1.6, 1.6])
h2("5.4 Academic mobility of Pakistan-affiliated researchers")
p("Across all countries, the persistence-2 rule identifies 50,310 international moves (49,676 after the quality filter); the largest corridors are the "
  "United States to China (4,339), China to the United States (2,129) and Hong Kong to China (941). Within the sample, "
  "18,967 researchers hold at least one Pakistani affiliation (quality-filtered). Of these, 16,010 are observed only in "
  "Pakistan, 1,432 left, 285 left and later returned, 936 first appear abroad and then join a Pakistani institution "
  "(predominantly researchers returning after doctoral studies abroad), and 304 pass through Pakistan; 9.1% of "
  "Pakistan-linked researchers have left at some point. Because careers are only partially observed in a sample, "
  "\"stayed\" is an upper bound and \"left\" a lower bound.")
fig("fig5_pk_flows.png", "Figure 4. Moves of researchers out of and into Pakistan per year (persistence ≥ 2 active years, quality-filtered).", 6.3)
p("**A reversal around 2020.** Figure 4 shows that from 2005 to 2020 more researchers moved into or returned to "
  "Pakistan than left, consistent with doctoral graduates returning home. Outflows rose steadily from 17 in 2015 to 85 "
  "in 2020, while inflows peaked at 94 in 2019. From 2021 the balance turned negative: 110, 121 and 105 researchers "
  "left in 2023–2025 against 57, 48 and 34 arrivals, a net loss of 53, 73 and 71 per year. (The most recent years are "
  "partly censored because a move must persist two active years.)")
fig("fig6_destinations.png", "Figure 5. Leading destination countries of researchers leaving Pakistan, and the Pakistani universities they leave from.", 6.4)
p("**Destinations and origins.** China and Saudi Arabia (119 researchers each) and the United Kingdom (105) are the "
  "leading destinations, followed by Malaysia (75), South Korea (71), the United States (65), Australia (50) and the "
  "United Arab Emirates (35). The United States ranks only sixth, contrary to common perception. The most frequent "
  "destination institutions are the University of Malaya (14), the University of Electronic Science and Technology of "
  "China (13), Imam Mohammad ibn Saud Islamic University (12), and Sejong University, the University of Galway, National "
  "Yunlin University of Science and Technology, Universiti Teknologi Petronas and Universiti Teknologi Malaysia (11 "
  "each). Departures concentrate in a few large public universities: COMSATS University Islamabad (151) and NUST (137) "
  "account for nearly a third, followed by FAST-NUCES (50), International Islamic University Islamabad (33) and LUMS "
  "(27). Arrivals into Pakistan come mainly from China (140), Malaysia (124), the United Kingdom (111) and the United "
  "States (93), the same countries that train Pakistani doctoral students.")
fig("fig7_career_stage.png", "Figure 6. Career stage at the time of moving abroad (years since first publication).", 5.2)
p("**Who moves.** Mobility is concentrated early in careers: 53.5% of moves abroad happen within five years of the "
  "researcher's first publication, with a mode at three years, matching the doctoral and postdoctoral stage. By field, "
  "movers work mainly in computer networks and communications (260), computer vision and pattern recognition (228), "
  "artificial intelligence (212) and information systems (141).")
table("Table 7. Sensitivity of Pakistan outflow counts to the persistence rule and the author-quality filter.",
      ["Persistence rule", "Moves out (unfiltered)", "Moves out (quality-filtered)", "Removed by filter"],
      [["≥ 1 active year", "2,337", "2,263", "3.2%"],
       ["≥ 2 active years (default)", "959", "929", "3.1%"],
       ["≥ 3 active years", "499", "477", "4.4%"]],
      [1.9, 1.5, 1.7, 1.2])
p("**Sensitivity.** Table 7 shows that the persistence rule matters far more than the quality filter: requiring two "
  "active years instead of one removes about 59% of candidate moves (short visits and noise), whereas the author-quality "
  "filter removes only 3–4%. The qualitative findings (rising outflow, the post-2020 reversal, the destination ranking) "
  "hold under every variant.")
h2("5.5 Scalability")
p("Table 8 and Figure 7 report the scaling benchmark. Increasing the input tenfold, from 7.2 million to 71.1 million "
  "scanned works, increased the combined silver and gold runtime from 164 s to 923 s, a factor of 5.6, so runtime grew "
  "sub-linearly as fixed costs (job start-up, Delta commits, small-table stages) were amortized. Shuffle volume grew "
  "close to linearly, from 1.35 GB to 15.8 GB. At full size, 16 and 64 shuffle partitions performed alike, while 200 "
  "partitions was 28% slower because of per-task scheduling overhead on four cores; on a multi-node cluster more "
  "partitions would be expected to pay off.")
table("Table 8. Silver + gold runtime by input size and shuffle-partition count (Apple M1, 8 GB, Spark local[4]).",
      ["Sample", "Works scanned", "Partitions", "Silver (s)", "Gold (s)", "Total (s)", "Shuffle (MB)"],
      [["10%", "7,206,318", "64", "71.8", "92.4", "164.2", "1,354"],
       ["25%", "17,449,008", "64", "146.0", "144.8", "290.8", "3,642"],
       ["50%", "35,105,998", "64", "263.6", "206.9", "470.5", "7,756"],
       ["100%", "71,099,277", "64", "532.6", "390.6", "923.2", "15,765"],
       ["100%", "71,099,277", "16", "574.8", "346.8", "921.6", "15,291"],
       ["100%", "71,099,277", "200", "592.1", "590.6", "1,182.6", "16,366"]],
      [0.6, 1.15, 0.85, 0.85, 0.8, 0.85, 1.0])
fig("fig4_scaling.png", "Figure 7. Silver, gold and total runtime against input size (64 shuffle partitions); the dashed line shows linear growth from the 10% run.", 5.2)
p("The complete production run on all 216 files took 8.0 minutes for silver, 6.3 minutes for gold, 6.2 minutes for "
  "the two as-of gold snapshots, 1.0 minute for mobility, 3.7 minutes for cohort extraction, about 65 minutes for "
  "incremental MiniLM embedding of 535,800 new works, and 25 minutes for the MiniLM evaluation.")
h2("5.6 Serving performance and application")
p("The API and web application start in 14–18 seconds. A supervisor query, including text embedding, FAISS retrieval, "
  "re-ranking of up to 2,000 candidates and evidence lookup, returns in about 0.4 seconds once warm (2.8 seconds for "
  "the first query), and all other pages read precomputed tables and respond immediately. Figures 8–10 show the "
  "matcher, the mobility observatory and a researcher profile. For the query \"low-resource NLP and machine "
  "translation for Urdu\" with Pakistan excluded, the top results are researchers at Lancaster University and "
  "Manchester Metropolitan University whose recent papers address Urdu word-sense disambiguation, Urdu-English text "
  "reuse, Urdu paraphrase detection and Urdu image captioning, each shown with its supporting papers and score "
  "breakdown.")
fig("app_match.png", "Figure 8. Supervisor matcher: query, ranking presets and filters (left); ranked supervisors with score breakdown, activity and evidence papers (right).", 6.3)
fig("app_mobility.png", "Figure 9. Mobility observatory for Pakistan: headline indicators, destination choropleth and leading destination countries.", 6.3)
fig("app_researcher.png", "Figure 10. Researcher profile: indicators, publishing activity, career path, co-authorship network and topics.", 6.3)

# ------------------------------------------------------------------------------------ 6 DISCUSSION
h1("6. Discussion")
h2("6.1 Achievement of the research objectives")
table("Table 9. Status of the research objectives.",
      ["Objective", "Outcome"],
      [["RO1 Pipeline", "Achieved. Bronze/silver/gold Delta lakehouse over the OpenAlex Parquet snapshot; 71.1M works scanned; scaling measured at 10–100% and three partition settings."],
       ["RO2 Ranking model", "Achieved and extended. Equation (1) implemented with four additional features, two-stage retrieval, five presets, adjustable weights and a gradient-boosted alternative."],
       ["RO3 Evaluation", "Achieved. Leakage-free move-prediction benchmark: 6.5% vs 1.9% (TF-IDF) and 0.1% (citations) Recall@10, with CIs, Pakistan subset and quality-filter ablation."],
       ["RO4 Mobility", "Achieved. 50,310 moves; Pakistan outflow, destinations, origin universities, career stage and fields, with a persistence × quality-filter sensitivity analysis."],
       ["RO5 Serving", "Achieved. FastAPI + DuckDB + FAISS backend and an eight-page Next.js application with sub-second queries."]],
      [1.4, 4.9])
h2("6.2 Interpreting the ranking accuracy")
p("An absolute Recall@10 of 6.5% should be read against the difficulty of the task: naming, out of 79,200 researchers, "
  "the one specific person a student later works with, using only papers written before the move. The choice of a "
  "supervisor also depends on factors absent from bibliographic data, such as funding, admission decisions, replies to "
  "emails, visas and personal networks, so many \"misses\" are plausible matches that were not the person who "
  "accepted the student. The retrieval-pool ceiling of 31% shows that much of the remaining gap stems from sparse "
  "profiles: in a 15% sample many researchers are represented by only one or two recent papers, so their vectors are "
  "noisy. Processing the full snapshot would densify profiles and is expected to raise both the ceiling and the final "
  "recall. Importantly, every SupervisorMatch variant outperforms keyword and prominence-based strategies by a margin "
  "well outside the confidence intervals, which is the comparison that matters to an applicant.")
h2("6.3 Interpreting the mobility findings")
p("The data point to a shift from brain circulation towards net loss for Pakistani computer science. Before 2021, "
  "returns from doctoral training abroad (China, Malaysia, the United Kingdom, the United States) outweighed "
  "departures, echoing the circulation pattern reported for Russia [20]. Since 2021, departures have roughly doubled "
  "while returns have fallen, and the destinations have shifted towards Asia and the Gulf rather than North America. "
  "The concentration of departures in COMSATS and NUST, together with the early career stage of movers, suggests that "
  "retention policies would be most effective if targeted at early-career researchers in a small number of large "
  "public universities. These are sample-based estimates and should be read as trends rather than national totals.")
h2("6.4 Threats to validity")
ul("**Sampling.** The corpus is a 15.3% random sample of works; country and institution counts scale with the sample, "
   "and individual careers are only partially observed, which lowers detected mobility and profile density.",
   "**Ground-truth proxy.** A new senior co-author at a new institution approximates, but does not equal, a doctoral "
   "supervisor; some targets are collaborators or postdoctoral hosts.",
   "**Conventions.** The senior-author and early-career proxies rely on computer-science authorship conventions that "
   "do not hold in every subfield.",
   "**Metadata noise.** Author disambiguation and missing affiliations affect both ranking and mobility; we flag "
   "suspicious profiles and report results with and without the filter.",
   "**Recency censoring.** Moves in 2024–2025 are under-counted because the persistence rule needs future years.")
h2("6.5 Ethical considerations")
p("The system uses only public bibliographic metadata, presents scores as indicators of topic alignment and activity "
  "rather than of quality, states on every page that it cannot show funding or open positions, marks flagged profiles, "
  "and stores no personal data from users (the shortlist remains in the user's browser). Mobility results are "
  "reported in aggregate; individual movers are shown only through information they published themselves.")

# ------------------------------------------------------------------------------------ 7 LIMITATIONS / FUTURE
h1("7. Limitations and Future Work")
ul("**Full-snapshot run.** The provided cluster notebook should be executed over all 1,898 files to remove sampling "
   "effects and densify researcher profiles.",
   "**Availability signals.** Combining research fit with signals of who is recruiting (crowdsourced applicant reports, "
   "advertised positions) would address the main limitation for applicants.",
   "**Better disambiguation.** Extracting observed ORCIDs would enable the proposal's ORCID-conflict filter; "
   "co-author-based identity checks could further reduce merged profiles.",
   "**Learned representations.** Fine-tuning the encoder on move-prediction pairs, or using graph neural networks over "
   "the co-authorship graph, may improve retrieval beyond the current 31% pool ceiling.",
   "**Broader scope.** Extending beyond computer science and to other origin countries requires only configuration "
   "changes.")

# ------------------------------------------------------------------------------------ 8 CONCLUSION
h1("8. Conclusion")
p("SupervisorMatch shows that an open scholarly graph, processed with a modern lakehouse stack, can support both a "
  "practical recommendation service and policy-relevant analysis. Working within the limits of a laptop, the pipeline "
  "streamed 71.1 million works from the OpenAlex snapshot, refined them through Delta Lake layers into profiles of "
  "2.46 million researchers, and served them through a sub-second search interface. On a strict historical benchmark "
  "the ranker identifies real future supervisors 3.3 times more often than keyword search, with collaboration-graph "
  "signals adding most beyond semantic fit. The mobility analysis provides the first open, sensitivity-tested evidence "
  "that Pakistan's computer-science research community moved from net circulation to net loss after 2020, with Asian "
  "and Gulf destinations now leading. Because the pipeline is configuration-driven and reproducible, the same system "
  "can be refreshed every quarter and extended to other disciplines and countries.")

# ------------------------------------------------------------------------------------ REFERENCES
REFS = [
 'J. Priem, H. Piwowar, and R. Orr, "OpenAlex: A fully-open index of scholarly works, authors, venues, institutions, and concepts," arXiv:2205.01833, 2022.',
 'K. Balog, Y. Fang, M. de Rijke, P. Serdyukov, and L. Si, "Expertise retrieval," *Found. Trends Inf. Retr.*, vol. 6, no. 2-3, pp. 127-256, 2012, doi: 10.1561/1500000024.',
 'A. Akbaritabar, T. Theile, and E. Zagheni, "Bilateral flows and rates of international migration of scholars for 210 countries for the period 1998-2020," *Sci. Data*, vol. 11, Art. no. 816, 2024, doi: 10.1038/s41597-024-03655-9.',
 'T. M. Siraj, S. Harikrishnan, M. Vincent, S. Chowdhary, and C. Meena, "Scientific mobility patterns of Indian researchers: Impact on career growth," arXiv:2509.18069, 2025.',
 'J. Tang, J. Zhang, L. Yao, J. Li, L. Zhang, and Z. Su, "ArnetMiner: Extraction and mining of academic social networks," in *Proc. 14th ACM SIGKDD Int. Conf. Knowl. Discov. Data Mining*, Las Vegas, NV, USA, 2008, pp. 990-998, doi: 10.1145/1401890.1402008.',
 'A. A. Ferreira, M. A. Goncalves, and A. H. F. Laender, "A brief survey of automatic methods for author name disambiguation," *ACM SIGMOD Rec.*, vol. 41, no. 2, pp. 15-26, 2012, doi: 10.1145/2350036.2350040.',
 'M. Zaharia *et al.*, "Apache Spark: A unified engine for big data processing," *Commun. ACM*, vol. 59, no. 11, pp. 56-65, 2016, doi: 10.1145/2934664.',
 'M. Armbrust, A. Ghodsi, R. Xin, and M. Zaharia, "Lakehouse: A new generation of open platforms that unify data warehousing and advanced analytics," in *Proc. 11th Conf. Innov. Data Syst. Res. (CIDR)*, Online, Jan. 2021.',
 'J. P. Alperin *et al.*, "An analysis of the suitability of OpenAlex for bibliometric analyses," arXiv:2404.17663, 2024.',
 'J. H. Culbert *et al.*, "Reference coverage analysis of OpenAlex compared to Web of Science and Scopus," arXiv:2401.16359, 2024.',
 'K. Wang, Z. Shen, C. Huang, C.-H. Wu, Y. Dong, and A. Kanakia, "Microsoft Academic Graph: When experts are not enough," *Quant. Sci. Stud.*, vol. 1, no. 1, pp. 396-413, 2020, doi: 10.1162/qss_a_00021.',
 'K. Lo, L. L. Wang, M. Neumann, R. Kinney, and D. S. Weld, "S2ORC: The Semantic Scholar Open Research Corpus," in *Proc. 58th Annu. Meeting Assoc. Comput. Linguistics*, Online, 2020, pp. 4969-4983, doi: 10.18653/v1/2020.acl-main.447.',
 'L. Charlin and R. S. Zemel, "The Toronto Paper Matching System: An automated paper-reviewer assignment system," in *Proc. ICML Workshop Peer Reviewing Publishing Models (PEER)*, 2013.',
 'L. Charlin, R. S. Zemel, and C. Boutilier, "A framework for optimizing paper matching," in *Proc. 27th Conf. Uncertainty Artif. Intell. (UAI)*, PMLR vol. R9, 2011, pp. 114-123.',
 'C. Wang, J. Han, Y. Jia, J. Tang, D. Zhang, Y. Yu, and J. Guo, "Mining advisor-advisee relationships from research publication networks," in *Proc. 16th ACM SIGKDD Int. Conf. Knowl. Discov. Data Mining*, Washington, DC, USA, 2010, pp. 203-212, doi: 10.1145/1835804.1835833.',
 'J. Liu, F. Xia, L. Wang, B. Xu, X. Kong, H. Tong, and I. King, "Shifu2: A network representation learning based model for advisor-advisee relationship mining," arXiv:2008.07097, 2020.',
 'A. Cohan, S. Feldman, I. Beltagy, D. Downey, and D. S. Weld, "SPECTER: Document-level representation learning using citation-informed transformers," in *Proc. 58th Annu. Meeting Assoc. Comput. Linguistics*, Online, 2020, pp. 2270-2282, doi: 10.18653/v1/2020.acl-main.207.',
 'N. Reimers and I. Gurevych, "Sentence-BERT: Sentence embeddings using Siamese BERT-networks," in *Proc. EMNLP-IJCNLP*, Hong Kong, China, 2019, pp. 3982-3992, doi: 10.18653/v1/D19-1410.',
 'J. Johnson, M. Douze, and H. Jegou, "Billion-scale similarity search with GPUs," *IEEE Trans. Big Data*, vol. 7, no. 3, pp. 535-547, Jul. 2021.',
 'A. Subbotin and S. Aref, "Brain drain and brain gain in Russia: Analyzing international migration of researchers by discipline using Scopus bibliometric data 1996-2020," *Scientometrics*, 2021, doi: 10.1007/s11192-021-04091-x.',
 'M. Armbrust *et al.*, "Delta Lake: High-performance ACID table storage over cloud object stores," *Proc. VLDB Endow.*, vol. 13, no. 12, pp. 3411-3424, 2020, doi: 10.14778/3415478.3415560.',
 'OpenAlex, "OpenAlex snapshot," OpenAlex Help Center. [Online]. Available: https://help.openalex.org/access/snapshot/ (accessed Dec. 13, 2026).',
 'OpenAlex, "Authors," OpenAlex Help Center. [Online]. Available: https://help.openalex.org/data/authors/ (accessed Dec. 13, 2026).',
 'W. Wang, F. Wei, L. Dong, H. Bao, N. Yang, and M. Zhou, "MiniLM: Deep self-attention distillation for task-agnostic compression of pre-trained transformers," in *Advances in Neural Information Processing Systems 33 (NeurIPS)*, 2020, pp. 5776-5788.',
 'Y. A. Malkov and D. A. Yashunin, "Efficient and robust approximate nearest neighbor search using hierarchical navigable small world graphs," *IEEE Trans. Pattern Anal. Mach. Intell.*, vol. 42, no. 4, pp. 824-836, 2020, doi: 10.1109/TPAMI.2018.2889473.',
 'P. S. Efraimidis and P. G. Spirakis, "Weighted random sampling with a reservoir," *Inf. Process. Lett.*, vol. 97, no. 5, pp. 181-185, 2006, doi: 10.1016/j.ipl.2005.11.003.',
 'J. H. Friedman, "Greedy function approximation: A gradient boosting machine," *Ann. Statist.*, vol. 29, no. 5, pp. 1189-1232, 2001, doi: 10.1214/aos/1013203451.',
 'B. Efron and R. J. Tibshirani, *An Introduction to the Bootstrap*. New York, NY, USA: Chapman & Hall, 1993.',
]
REF_NOTE = ("Entries [1]–[21] and [24]–[28] cite peer-reviewed papers, books and preprints; [22] and [23] reference "
            "official OpenAlex documentation used for snapshot structure and author-field specifications.")


# ==================================================================================== RENDERERS
def inline_html(t):
    t = html.escape(t)
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    t = re.sub(r"\*(.+?)\*", r"<i>\1</i>", t)
    return t


def build_html():
    css = """
    @page { size: A4; margin: 2.2cm 2.1cm 2.2cm 2.1cm; @bottom-center { content: counter(page); } }
    body { font-family: 'Calibri', 'Carlito', 'Helvetica Neue', Arial, sans-serif; font-size: 10.8pt; line-height: 1.42; color: #111; }
    h1.title { font-size: 19pt; line-height: 1.2; margin: 0 0 10px; }
    .meta { font-size: 10.5pt; color: #333; margin: 2px 0; }
    .abstract { margin: 18px 0 6px; padding: 10px 14px; border-left: 3px solid #0f766e; background: #f4f8f7; text-align: justify; }
    .kw { font-size: 10pt; margin-bottom: 14px; }
    h1 { font-size: 14pt; margin: 20px 0 6px; page-break-after: avoid; }
    h2 { font-size: 12pt; margin: 14px 0 4px; page-break-after: avoid; }
    p { margin: 0 0 8px; text-align: justify; }
    ul, ol { margin: 0 0 8px 0; padding-left: 22px; } li { margin-bottom: 4px; text-align: justify; }
    table { border-collapse: collapse; width: 100%; margin: 6px 0 4px; font-size: 9.2pt; page-break-inside: auto; }
    tr { page-break-inside: avoid; }
    th, td { border: 1px solid #999; padding: 3px 5px; vertical-align: top; text-align: left; }
    th { background: #eee; }
    .cap { font-size: 9.5pt; margin: 2px 0 12px; }
    figure { margin: 10px 0 12px; text-align: center; page-break-inside: avoid; }
    figure img { max-width: 100%; }
    figcaption { font-size: 9.5pt; text-align: left; margin-top: 4px; }
    .eq { font-family: 'Cambria Math', 'STIX Two Math', 'Times New Roman', serif; font-size: 11pt; margin: 6px 0 10px 24px; }
    .ref { font-size: 9.8pt; margin: 0 0 5px; padding-left: 28px; text-indent: -28px; text-align: left; }
    """
    out = [f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>{html.escape(TITLE)}</title><style>{css}</style></head><body>",
           f"<h1 class='title'>{html.escape(TITLE)}</h1>"] + [f"<div class='meta'>{html.escape(m)}</div>" for m in META]
    for b in C:
        k = b[0]
        if k == "abstract":
            out.append(f"<div class='abstract'><b>Abstract.</b> {inline_html(b[1])}</div>")
        elif k == "kw":
            out.append(f"<div class='kw'><b>Keywords:</b> {inline_html(b[1])}</div>")
        elif k in ("h1", "h2", "h3"):
            out.append(f"<{k}>{inline_html(b[1])}</{k}>")
        elif k == "p":
            out.append(f"<p>{inline_html(b[1])}</p>")
        elif k in ("ul", "ol"):
            out.append(f"<{k}>" + "".join(f"<li>{inline_html(i)}</li>" for i in b[1]) + f"</{k}>")
        elif k == "eq":
            out.append(f"<div class='eq'>{inline_html(b[1])}</div>")
        elif k == "table":
            _, cap, head, rows, widths = b
            tw = sum(widths) if widths else None
            cols = "".join(f"<col style='width:{w / tw * 100:.1f}%'>" for w in widths) if widths else ""
            out.append(f"<table><colgroup>{cols}</colgroup><tr>" + "".join(f"<th>{inline_html(h)}</th>" for h in head) + "</tr>"
                       + "".join("<tr>" + "".join(f"<td>{inline_html(c)}</td>" for c in r) + "</tr>" for r in rows)
                       + f"</table><div class='cap'>{inline_html(cap)}</div>")
        elif k == "fig":
            _, f, cap, w = b
            out.append(f"<figure><img src='figures/{f}' style='width:{min(w, 6.4) / 6.4 * 100:.0f}%'><figcaption>{inline_html(cap)}</figcaption></figure>")
    out.append("<h1>References</h1>")
    out.append(f"<p>{inline_html(REF_NOTE)}</p>")
    out += [f"<p class='ref'>[{i}]&nbsp;&nbsp;{inline_html(r)}</p>" for i, r in enumerate(REFS, 1)]
    out.append("</body></html>")
    (HERE / "SupervisorMatch_Final_Paper.html").write_text("\n".join(out), encoding="utf-8")


def build_docx():
    from docx import Document
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Cm, Inches, Pt, RGBColor

    d = Document()
    for s in d.sections:
        s.page_height, s.page_width = Cm(29.7), Cm(21.0)
        s.left_margin = s.right_margin = Cm(2.1)
        s.top_margin = s.bottom_margin = Cm(2.2)
    st = d.styles["Normal"]
    st.font.name = "Calibri"; st.font.size = Pt(10.5)
    st.paragraph_format.space_after = Pt(5); st.paragraph_format.line_spacing = 1.15
    for name, size in (("Heading 1", 14), ("Heading 2", 12), ("Heading 3", 11)):
        hs = d.styles[name]; hs.font.name = "Calibri"; hs.font.size = Pt(size); hs.font.bold = True
        hs.font.color.rgb = RGBColor(0x11, 0x11, 0x11)
        hs.paragraph_format.space_before = Pt(12 if size == 14 else 9); hs.paragraph_format.space_after = Pt(4)

    # page numbers
    fp = d.sections[0].footer.paragraphs[0]; fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = fp.add_run()
    for tag, text in (("begin", None), (None, "PAGE"), ("end", None)):
        if tag:
            e = OxmlElement("w:fldChar"); e.set(qn("w:fldCharType"), tag); r._r.append(e)
        else:
            e = OxmlElement("w:instrText"); e.set(qn("xml:space"), "preserve"); e.text = text; r._r.append(e)

    def runs(par, text, size=None, italic_all=False):
        for part in re.split(r"(\*\*.+?\*\*|\*.+?\*)", text):
            if not part:
                continue
            if part.startswith("**"):
                rr = par.add_run(part[2:-2]); rr.bold = True
            elif part.startswith("*"):
                rr = par.add_run(part[1:-1]); rr.italic = True
            else:
                rr = par.add_run(part)
            if size: rr.font.size = Pt(size)
            if italic_all: rr.italic = True
        return par

    def shade(cell, color):
        tcPr = cell._tc.get_or_add_tcPr(); sh = OxmlElement("w:shd")
        sh.set(qn("w:val"), "clear"); sh.set(qn("w:color"), "auto"); sh.set(qn("w:fill"), color); tcPr.append(sh)

    t = d.add_paragraph(); rr = t.add_run(TITLE); rr.bold = True; rr.font.size = Pt(18)
    for m in META:
        mp = d.add_paragraph(m); mp.paragraph_format.space_after = Pt(1)
    for b in C:
        k = b[0]
        if k == "abstract":
            ap = d.add_paragraph(); ap.paragraph_format.space_before = Pt(12)
            ap.paragraph_format.left_indent = Cm(0.4); ap.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            x = ap.add_run("Abstract. "); x.bold = True; runs(ap, b[1])
        elif k == "kw":
            kp = d.add_paragraph(); kp.paragraph_format.left_indent = Cm(0.4)
            x = kp.add_run("Keywords: "); x.bold = True; runs(kp, b[1])
        elif k in ("h1", "h2", "h3"):
            d.add_heading(b[1], level={"h1": 1, "h2": 2, "h3": 3}[k])
        elif k == "p":
            pp = runs(d.add_paragraph(), b[1]); pp.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        elif k in ("ul", "ol"):
            for item in b[1]:
                lp = runs(d.add_paragraph(style="List Bullet" if k == "ul" else "List Number"), item)
                lp.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        elif k == "eq":
            ep = d.add_paragraph(); ep.paragraph_format.left_indent = Cm(0.8)
            x = ep.add_run(b[1]); x.font.name = "Cambria Math"; x.font.size = Pt(11)
        elif k == "table":
            _, cap, head, rows, widths = b
            tb = d.add_table(rows=1, cols=len(head)); tb.style = "Table Grid"; tb.alignment = WD_TABLE_ALIGNMENT.CENTER
            for i, h in enumerate(head):
                c = tb.rows[0].cells[i]; c.text = ""; runs(c.paragraphs[0], f"**{h}**", 9); shade(c, "EEEEEE")
            for row in rows:
                cells = tb.add_row().cells
                for i, val in enumerate(row):
                    cells[i].text = ""; runs(cells[i].paragraphs[0], val, 9)
            if widths:
                scale = 6.8 / sum(widths)
                for row in tb.rows:
                    for i, w in enumerate(widths):
                        row.cells[i].width = Inches(w * scale)
            cp = runs(d.add_paragraph(), cap, 9.5); cp.paragraph_format.space_after = Pt(10)
        elif k == "fig":
            _, f, cap, w = b
            fp2 = d.add_paragraph(); fp2.alignment = WD_ALIGN_PARAGRAPH.CENTER
            fp2.add_run().add_picture(str(FIG / f), width=Inches(min(w, 6.5)))
            cp = runs(d.add_paragraph(), cap, 9.5); cp.paragraph_format.space_after = Pt(10)
    d.add_heading("References", level=1)
    d.add_paragraph(REF_NOTE)
    for i, ref in enumerate(REFS, 1):
        rp = d.add_paragraph(); rp.paragraph_format.left_indent = Cm(0.9); rp.paragraph_format.first_line_indent = Cm(-0.9)
        runs(rp, f"[{i}]  {ref}", 9.8)
    d.save(HERE / "SupervisorMatch_Final_Paper.docx")


if __name__ == "__main__":
    build_html()
    build_docx()
    print("written:", HERE / "SupervisorMatch_Final_Paper.html", HERE / "SupervisorMatch_Final_Paper.docx")
