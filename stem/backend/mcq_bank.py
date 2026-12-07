"""Expanded High-Yield MCQ Bank & Specialization Catalog for BDS, BPT, and MBBS (<5ms load)."""

from __future__ import annotations

from typing import Any

INSTANT_MCQ_BANK: list[dict[str, Any]] = [
    # --- BDS (DENTAL) ---
    {
        "id": "bds_molar_1", "course": "BDS", "subject": "Dental Anatomy", "topic": "Mandibular First Molar",
        "question": "Which cusp is usually the smallest on a permanent mandibular first molar?",
        "options": ["Mesiobuccal cusp", "Distobuccal cusp", "Distolingual cusp", "Distal cusp"],
        "correct_index": 3,
        "explanation": "The permanent mandibular first molar typically has 5 cusps; the distal cusp is the smallest.",
        "high_yield_pearl": "5 cusps (MB, DB, D, ML, DL); 2 roots (Mesial with 2 canals, Distal with 1-2 canals).",
    },
    {
        "id": "bds_molar_2", "course": "BDS", "subject": "Dental Anatomy", "topic": "Maxillary First Molar",
        "question": "The Cusp of Carabelli is a characteristic non-functional tubercle found on the:",
        "options": ["Mesiobuccal cusp of mandibular 1st molar", "Mesiolingual (mesiopalatal) cusp of maxillary 1st molar", "Distolingual cusp of maxillary 2nd molar", "Lingual cusp of mandibular 1st premolar"],
        "correct_index": 1,
        "explanation": "Cusp of Carabelli is located on the palatal surface of the mesiopalatal cusp of the permanent maxillary first molar (and primary maxillary 2nd molar).",
        "high_yield_pearl": "Oblique ridge connects mesiopalatal and distobuccal cusps on maxillary molars.",
    },
    {
        "id": "bds_caries_1", "course": "BDS", "subject": "Oral Pathology", "topic": "Dental Caries",
        "question": "In smooth-surface enamel caries, which zone represents the advancing front of demineralization?",
        "options": ["Surface zone", "Body of the lesion", "Dark zone", "Translucent zone"],
        "correct_index": 3,
        "explanation": "The translucent zone is the deepest advancing front (~1% pore volume), followed by dark zone, body, and intact surface zone.",
        "high_yield_pearl": "Remember 'S-B-D-T' from outside to inside: Surface -> Body -> Dark -> Translucent.",
    },
    {
        "id": "bds_oralpath_2", "course": "BDS", "subject": "Oral Pathology", "topic": "Odontogenic Cysts",
        "question": "Which odontogenic cyst characteristically shows 'daughter cysts' (satellite cysts) and high recurrence?",
        "options": ["Radicular cyst", "Dentigerous cyst", "Odontogenic keratocyst (OKC)", "Eruption cyst"],
        "correct_index": 2,
        "explanation": "OKC features parakeratinized stratified squamous epithelium (6–8 cells thick) with palisaded basal layer and satellite/daughter cysts causing high recurrence.",
        "high_yield_pearl": "Multiple OKCs + bifid ribs + basal cell carcinomas = Gorlin-Goltz syndrome (PTCH1 gene).",
    },
    {
        "id": "bds_la_1", "course": "BDS", "subject": "Oral Surgery", "topic": "Local Anesthesia",
        "question": "What is the maximum recommended dose of Lignocaine with Adrenaline (1:100,000) in a healthy adult?",
        "options": ["2 mg/kg", "4.4 mg/kg", "7 mg/kg (max 500 mg)", "10 mg/kg"],
        "correct_index": 2,
        "explanation": "With epinephrine vasoconstrictor, Lignocaine max dose is 7 mg/kg (up to 500 mg); without vasoconstrictor it is 4.4 mg/kg.",
        "high_yield_pearl": "Vasoconstrictor slows systemic absorption, extending duration and increasing safe max dose.",
    },
    {
        "id": "bds_omfs_2", "course": "BDS", "subject": "Oral Surgery", "topic": "Mandibular Fractures & Spaces",
        "question": "Ludwig's angina is a rapidly spreading bilateral cellulitis involving which fascial spaces?",
        "options": ["Canine, buccal, and pterygomandibular spaces", "Submandibular, sublingual, and submental spaces bilaterally", "Temporal and masseteric spaces", "Parotid and parapharyngeal spaces only"],
        "correct_index": 1,
        "explanation": "Ludwig's angina classically involves bilateral submandibular, sublingual, and submental spaces, usually from lower 2nd/3rd molar infection, risking airway obstruction.",
        "high_yield_pearl": "Most urgent immediate priority in Ludwig's angina = Airway protection!",
    },
    {
        "id": "bds_endo_1", "course": "BDS", "subject": "Endodontics", "topic": "Root Canal Anatomy",
        "question": "Which maxillary tooth most commonly exhibits two canals (MB1 and MB2) in its mesiobuccal root?",
        "options": ["Maxillary central incisor", "Maxillary first molar", "Maxillary canine", "Maxillary second premolar"],
        "correct_index": 1,
        "explanation": "Over 60–90% of maxillary first molars have a second mesiobuccal (MB2) canal located palatal to MB1.",
        "high_yield_pearl": "Missing the MB2 canal is the #1 cause of endodontic failure in maxillary first molars.",
    },
    {
        "id": "bds_endo_2", "course": "BDS", "subject": "Endodontics", "topic": "Irrigation & Disinfection",
        "question": "Which combination of root canal irrigants effectively removes both organic tissue and inorganic smear layer?",
        "options": ["Normal saline + hydrogen peroxide", "Sodium hypochlorite (NaOCl) + EDTA (17%)", "Chlorhexidine + distilled water", "Eugenol + alcohol"],
        "correct_index": 1,
        "explanation": "NaOCl dissolves necrotic pulp tissue/biofilm (organic), while 17% EDTA chelates calcium to remove the inorganic smear layer.",
        "high_yield_pearl": "Never mix NaOCl directly with Chlorhexidine — it forms a toxic brown precipitate (parachloroaniline).",
    },
    {
        "id": "bds_perio_1", "course": "BDS", "subject": "Periodontology", "topic": "Periodontal Ligament Fibers",
        "question": "Which periodontal ligament (PDL) principal fiber group resists vertical masticatory forces most directly?",
        "options": ["Alveolar crest fibers", "Horizontal fibers", "Oblique fibers", "Apical fibers"],
        "correct_index": 2,
        "explanation": "Oblique fibers form the largest PDL group, running coronally from cementum to bone to convert vertical biting pressure into tension.",
        "high_yield_pearl": "Oblique = largest group; Transseptal = interproximal supra-alveolar fibers.",
    },
    {
        "id": "bds_prostho_1", "course": "BDS", "subject": "Prosthodontics", "topic": "Complete Denture Retention",
        "question": "Which physical factor plays the most critical role in complete denture retention via thin salivary film?",
        "options": ["Atmospheric pressure alone", "Surface tension & adhesion/cohesion", "Muscular balance only", "Undercut engagement"],
        "correct_index": 1,
        "explanation": "Adhesion, cohesion, and interfacial surface tension across a thin salivary meniscus provide primary complete denture retention.",
        "high_yield_pearl": "Posterior palatal seal (Ah-line) maintains peripheral border seal against dislodgment.",
    },
    {
        "id": "bds_ortho_1", "course": "BDS", "subject": "Orthodontics", "topic": "Angle's Classification",
        "question": "In Angle's Class II Division 1 malocclusion, the mesiobuccal cusp of the maxillary first molar occludes:",
        "options": ["In the buccal groove of mandibular 1st molar", "Mesial to the buccal groove of mandibular 1st molar", "Distal to the buccal groove", "End-to-end with distal cusp"],
        "correct_index": 1,
        "explanation": "Class II occurs when the upper molar mesiobuccal cusp is mesial to the mandibular buccal groove, with proclined upper incisors in Div 1.",
        "high_yield_pearl": "Class II Div 2 = retroclined maxillary central incisors with deep overbite.",
    },
    # --- BPT (PHYSIOTHERAPY) ---
    {
        "id": "bpt_gait_1", "course": "BPT", "subject": "Biomechanics", "topic": "Human Gait Cycle",
        "question": "Which phase of the normal human gait cycle occupies approximately 60% of the total cycle?",
        "options": ["Swing phase", "Stance phase", "Double support only", "Terminal swing"],
        "correct_index": 1,
        "explanation": "Normal gait consists of ~60% stance phase (foot on ground) and ~40% swing phase.",
        "high_yield_pearl": "Running eliminates double support and introduces a double float phase.",
    },
    {
        "id": "bpt_gait_2", "course": "BPT", "subject": "Biomechanics", "topic": "Pathological Gait",
        "question": "A patient drops the contralateral pelvis during single-leg stance (positive Trendelenburg sign) due to weakness of:",
        "options": ["Quadriceps femoris", "Gluteus medius & minimus", "Iliopsoas", "Tibialis anterior"],
        "correct_index": 1,
        "explanation": "Ipsilateral gluteus medius (superior gluteal nerve L4-S1) stabilizes the pelvis during stance; weakness causes contralateral pelvic drop.",
        "high_yield_pearl": "Gluteus medius weakness -> Trendelenburg gait; Tibialis anterior weakness -> High-stepping (foot drop) gait.",
    },
    {
        "id": "bpt_plexus_1", "course": "BPT", "subject": "Neuro Physiotherapy", "topic": "Brachial Plexus",
        "question": "Erb-Duchenne palsy ('Waiter's tip' deformity) results from injury to which region of the brachial plexus?",
        "options": ["Lower trunk (C8-T1)", "Upper trunk / Erb's point (C5-C6)", "Medial cord", "Posterior cord"],
        "correct_index": 1,
        "explanation": "Upper trunk (C5-C6) injury paralyzes deltoid, supraspinatus, biceps, and brachioradialis -> arm adducted, medially rotated, forearm pronated.",
        "high_yield_pearl": "Klumpke's palsy (C8-T1) = Claw hand + possible Horner syndrome.",
    },
    {
        "id": "bpt_neuro_2", "course": "BPT", "subject": "Neuro Physiotherapy", "topic": "Stroke & PNF Rehabilitation",
        "question": "In PNF (Proprioceptive Neuromuscular Facilitation), which technique alternates isometric contractions of agonist and antagonist to build stability?",
        "options": ["Hold-Relax", "Contract-Relax", "Rhythmic Stabilization", "Repeated Stretch"],
        "correct_index": 2,
        "explanation": "Rhythmic Stabilization applies alternating isometric resistance to agonists and antagonists without joint motion to promote co-contraction and stability.",
        "high_yield_pearl": "Hold-Relax = isometric contraction for tight muscles to increase ROM; Rhythmic Initiation = teaches movement in Parkinson's.",
    },
    {
        "id": "bpt_knee_1", "course": "BPT", "subject": "Ortho Physiotherapy", "topic": "Knee Joint & ACL",
        "question": "Which special test is considered the most sensitive for detecting an Anterior Cruciate Ligament (ACL) tear?",
        "options": ["McMurray test", "Lachman test", "Posterior drawer test", "Apley compression test"],
        "correct_index": 1,
        "explanation": "The Lachman test (20–30° knee flexion) minimizes hamstring guarding and is the most sensitive test for ACL tears.",
        "high_yield_pearl": "Screw-home mechanism: tibia externally rotates on femur during the last 15° of knee extension.",
    },
    {
        "id": "bpt_ortho_2", "course": "BPT", "subject": "Ortho Physiotherapy", "topic": "Adhesive Capsulitis",
        "question": "In Frozen Shoulder (Adhesive Capsulitis), what is the classic capsular pattern of restriction?",
        "options": ["Internal rotation > Abduction > External rotation", "External rotation > Abduction > Internal rotation", "Flexion > Extension > Adduction", "Abduction only"],
        "correct_index": 1,
        "explanation": "Cyriax's capsular pattern for the glenohumeral joint shows greatest limitation in External Rotation, followed by Abduction, then Internal Rotation.",
        "high_yield_pearl": "Inferior glide mobilization specifically improves shoulder abduction ROM.",
    },
    {
        "id": "bpt_electro_1", "course": "BPT", "subject": "Electrotherapy", "topic": "TENS & Pain Gate",
        "question": "Conventional (high-frequency) TENS relieves acute pain primarily by stimulating which nerve fibers?",
        "options": ["C fibers", "A-delta fibers", "A-beta large myelinated fibers", "B preganglionic fibers"],
        "correct_index": 2,
        "explanation": "High-frequency low-intensity TENS activates fast A-beta mechanoreceptors, closing the dorsal horn substantia gelatinosa pain gate.",
        "high_yield_pearl": "Acupuncture-like low-frequency TENS works via endogenous endorphin release.",
    },
    {
        "id": "bpt_electro_2", "course": "BPT", "subject": "Electrotherapy", "topic": "Ultrasound & IFT",
        "question": "Which ultrasound frequency penetrates deeper (up to ~5 cm) for treating deep hip or lumbar muscles?",
        "options": ["3 MHz", "1 MHz", "10 MHz", "0.1 MHz"],
        "correct_index": 1,
        "explanation": "1 MHz therapeutic ultrasound penetrates deeper (~3–5 cm), whereas 3 MHz is absorbed superficially (~1–2 cm).",
        "high_yield_pearl": "Pulsed ultrasound (20% duty cycle) delivers non-thermal healing for acute inflammation.",
    },
    {
        "id": "bpt_resp_1", "course": "BPT", "subject": "Cardiopulmonary PT", "topic": "Postural Drainage",
        "question": "To drain secretions from the posterior basal segments of the lower lobes, how should the patient be positioned?",
        "options": ["Supine with head elevated 30°", "Prone with hips elevated (Trendelenburg) ~45°", "Sitting upright leaning forward", "Left lateral decubitus flat"],
        "correct_index": 1,
        "explanation": "Gravity-assisted drainage of posterior basal lower lobes requires prone positioning with head-down tilt (hips elevated).",
        "high_yield_pearl": "Avoid Trendelenburg in raised ICP, severe hypertension, or acute hemoptysis.",
    },
    {
        "id": "bpt_kines_1", "course": "BPT", "subject": "Kinesiology", "topic": "Shoulder Scapulohumeral Rhythm",
        "question": "During full 180° shoulder abduction, what is the classic ratio of glenohumeral to scapulothoracic motion?",
        "options": ["1:1", "2:1 (120° GH : 60° ST)", "3:1", "1:2"],
        "correct_index": 1,
        "explanation": "After the initial ~30° setting phase, glenohumeral elevation contributes 120° and scapular upward rotation contributes 60° (2:1 ratio).",
        "high_yield_pearl": "Upper trapezius, lower trapezius, and serratus anterior form the force couple for upward rotation.",
    },
    # --- MBBS (MEDICINE) ---
    {
        "id": "mbbs_cardiac_1", "course": "MBBS", "subject": "Physiology", "topic": "Cardiac Cycle & Heart Sounds",
        "question": "The first heart sound (S1 - 'Lubb') is produced primarily by:",
        "options": ["Closure of aortic and pulmonary valves", "Closure of mitral and tricuspid (AV) valves", "Rapid ventricular filling", "Atrial contraction"],
        "correct_index": 1,
        "explanation": "S1 marks the onset of ventricular systole due to closure of the AV (mitral & tricuspid) valves.",
        "high_yield_pearl": "S3 = rapid passive filling; S4 = stiff ventricle ('atrial kick').",
    },
    {
        "id": "mbbs_phys_2", "course": "MBBS", "subject": "Physiology", "topic": "Renal & JGA",
        "question": "Which structure acts as the primary osmoreceptor/chemoreceptor sensing NaCl delivery at the distal tubule?",
        "options": ["Podocytes", "Macula densa cells", "Mesangial cells", "Loop of Henle thin descending limb"],
        "correct_index": 1,
        "explanation": "Macula densa cells in the thick ascending limb/DCT sense tubular NaCl concentration and regulate GFR via tubuloglomerular feedback.",
        "high_yield_pearl": "JG cells (granular cells) in the afferent arteriole secrete Renin.",
    },
    {
        "id": "mbbs_cn_1", "course": "MBBS", "subject": "Anatomy", "topic": "Cranial Nerves",
        "question": "Which cranial nerve exits the brainstem from the dorsal aspect and has the longest intracranial course?",
        "options": ["Oculomotor (CN III)", "Trochlear (CN IV)", "Abducens (CN VI)", "Facial (CN VII)"],
        "correct_index": 1,
        "explanation": "The Trochlear nerve (CN IV) is the only cranial nerve emerging dorsally from the brainstem and innervates the Superior Oblique muscle.",
        "high_yield_pearl": "SO4 (Superior Oblique -> CN IV), LR6 (Lateral Rectus -> CN VI), all others -> CN III.",
    },
    {
        "id": "mbbs_anat_2", "course": "MBBS", "subject": "Anatomy", "topic": "Cavernous Sinus",
        "question": "Which cranial nerve runs THROUGH the lumen of the cavernous sinus alongside the internal carotid artery (not in the lateral wall)?",
        "options": ["Oculomotor (CN III)", "Trochlear (CN IV)", "Abducens (CN VI)", "Ophthalmic (V1)"],
        "correct_index": 2,
        "explanation": "CN VI (Abducens) runs medially inside the cavernous sinus inferolateral to the ICA, making it the first nerve affected in cavernous sinus thrombosis.",
        "high_yield_pearl": "Lateral wall top-to-bottom: III, IV, V1, V2 ('O TOM CAT' -> OTOM inside wall, CA=ICA+VI inside!).",
    },
    {
        "id": "mbbs_pharma_1", "course": "MBBS", "subject": "Pharmacology", "topic": "Autonomic Drugs & Antidotes",
        "question": "Which drug acts as a competitive muscarinic antagonist used first-line in organophosphate poisoning?",
        "options": ["Pilocarpine", "Atropine", "Neostigmine", "Prazosin"],
        "correct_index": 1,
        "explanation": "Atropine blocks excess ACh at muscarinic receptors (reversing DUMBBELLS symptoms); Pralidoxime regenerates AChE at nicotinic NMJ.",
        "high_yield_pearl": "Atropinization endpoint: clear lung secretions, dry axilla, tachycardia.",
    },
    {
        "id": "mbbs_pharma_2", "course": "MBBS", "subject": "Pharmacology", "topic": "Beta-Lactams & MRSA",
        "question": "Which antibiotic is the drug of choice for severe Methicillin-Resistant Staphylococcus aureus (MRSA) bacteremia?",
        "options": ["Amoxicillin", "Ceftriaxone", "Vancomycin (IV)", "Penicillin G"],
        "correct_index": 2,
        "explanation": "MRSA acquires the mecA gene (altered PBP2a) conferring resistance to almost all beta-lactams (except ceftaroline); IV Vancomycin is first-line.",
        "high_yield_pearl": "Vancomycin rapid infusion -> 'Red Man Syndrome' (histamine release, not true IgE allergy).",
    },
    {
        "id": "mbbs_path_1", "course": "MBBS", "subject": "Pathology", "topic": "Necrosis & Inflammation",
        "question": "Caseous necrosis, characterized by cheese-like gross appearance and granulomas, is classic for:",
        "options": ["Acute myocardial infarction", "Brain infarction", "Tuberculosis", "Acute pancreatitis"],
        "correct_index": 2,
        "explanation": "Mycobacterium tuberculosis triggers epithelioid granulomas with Langhans giant cells and central caseous necrosis.",
        "high_yield_pearl": "Brain = Liquefactive; Heart = Coagulative; Pancreas = Enzymatic fat necrosis.",
    },
    {
        "id": "mbbs_med_1", "course": "MBBS", "subject": "Medicine", "topic": "Circle of Willis & Stroke",
        "question": "A patient presents with contralateral lower-limb weakness and urinary incontinence. Which artery is occluded?",
        "options": ["Middle cerebral artery (MCA)", "Anterior cerebral artery (ACA)", "Posterior cerebral artery (PCA)", "Basilar artery"],
        "correct_index": 1,
        "explanation": "ACA supplies the medial frontal/parietal cortex (leg area of motor/sensory homunculus + paracentral lobule for micturition).",
        "high_yield_pearl": "MCA = contralateral face/arm weakness + aphasia; PCA = homonymous hemianopia with macular sparing.",
    },
    {
        "id": "mbbs_surgery_1", "course": "MBBS", "subject": "Surgery", "topic": "Hernias & Inguinal Canal",
        "question": "A direct inguinal hernia protrudes through Hesselbach's triangle, which lies:",
        "options": ["Lateral to inferior epigastric vessels", "Medial to inferior epigastric vessels", "Below the inguinal ligament", "Through the femoral ring"],
        "correct_index": 1,
        "explanation": "Hesselbach's triangle is bounded medially by rectus abdominis, laterally by inferior epigastric vessels, and inferiorly by inguinal ligament.",
        "high_yield_pearl": "Indirect = Lateral (deep ring); Direct = Medial (Hesselbach's triangle).",
    },
    {
        "id": "mbbs_obg_1", "course": "MBBS", "subject": "OBG", "topic": "Preeclampsia & Eclampsia",
        "question": "What is the drug of choice for preventing and controlling seizures in severe preeclampsia/eclampsia?",
        "options": ["Diazepam", "Phenytoin", "Magnesium sulfate (MgSO4)", "Labetalol"],
        "correct_index": 2,
        "explanation": "Magnesium sulfate (Pritchard or Zuspan regimen) is the gold-standard anticonvulsant for eclampsia prophylaxis and treatment.",
        "high_yield_pearl": "Monitor patellar reflex, respiratory rate (>12-14/min), and urine output (>30 mL/hr); antidote is Calcium gluconate.",
    },
]

SPECIALIZATIONS = {
    "BDS": ["All BDS", "Dental Anatomy", "Oral Pathology", "Oral Surgery", "Endodontics", "Periodontology", "Prosthodontics", "Orthodontics"],
    "BPT": ["All BPT", "Biomechanics", "Kinesiology", "Electrotherapy", "Neuro Physiotherapy", "Ortho Physiotherapy", "Cardiopulmonary PT"],
    "MBBS": ["All MBBS", "Anatomy", "Physiology", "Pathology", "Pharmacology", "Medicine", "Surgery", "OBG"],
}

CURATED_TOPICS_CATALOG = [
    {"id": "cranial_nerves", "course": "MBBS", "subject": "Anatomy", "title": "Cranial Nerves I–XII", "subtitle": "Foramina, Nuclei & Palsies", "tag": "TOP 10 ANATOMY", "color": "linear-gradient(135deg,#dc2626,#7f1d1d,#18181b)"},
    {"id": "cavernous_sinus", "course": "MBBS", "subject": "Anatomy", "title": "Cavernous Sinus Relations", "subtitle": "Lateral Wall vs Lumen Nerves", "tag": "HIGH YIELD", "color": "linear-gradient(135deg,#e11d48,#881337,#18181b)"},
    {"id": "cardiac_cycle", "course": "MBBS", "subject": "Physiology", "title": "Cardiac Cycle & ECG", "subtitle": "Heart Sounds & Wiggers", "tag": "PHYSIOLOGY", "color": "linear-gradient(135deg,#ef4444,#991b1b,#0f172a)"},
    {"id": "autonomic_pharma", "course": "MBBS", "subject": "Pharmacology", "title": "Autonomic Pharmacology", "subtitle": "Antidotes & Receptors", "tag": "EXAM FAVORITE", "color": "linear-gradient(135deg,#6366f1,#312e81,#0f172a)"},
    {"id": "necrosis_path", "course": "MBBS", "subject": "Pathology", "title": "Necrosis & Granulomas", "subtitle": "TB, Infarcts & Staining", "tag": "PATHOLOGY", "color": "linear-gradient(135deg,#db2777,#831843,#18181b)"},
    {"id": "inguinal_hernia", "course": "MBBS", "subject": "Surgery", "title": "Inguinal Canal & Hernias", "subtitle": "Hesselbach Triangle", "tag": "SURGERY CORE", "color": "linear-gradient(135deg,#ea580c,#7c2d12,#18181b)"},
    {"id": "eclampsia_obg", "course": "MBBS", "subject": "OBG", "title": "Eclampsia & MgSO4", "subtitle": "Pritchard Regimen & Toxicity", "tag": "OBG CLINICAL", "color": "linear-gradient(135deg,#c026d3,#701a75,#18181b)"},
    {"id": "molar_anatomy", "course": "BDS", "subject": "Dental Anatomy", "title": "Mandibular First Molar", "subtitle": "5 Cusps & Root Canals", "tag": "DADH #1", "color": "linear-gradient(135deg,#0284c7,#075985,#09090b)"},
    {"id": "dental_caries", "course": "BDS", "subject": "Oral Pathology", "title": "Dental Caries & Zones", "subtitle": "Histopathology S-B-D-T", "tag": "ORAL PATH", "color": "linear-gradient(135deg,#2563eb,#1e3a8a,#09090b)"},
    {"id": "local_anesthesia", "course": "BDS", "subject": "Oral Surgery", "title": "Local Anesthesia & IANB", "subtitle": "Max Doses & Landmarks", "tag": "OMFS VIVA", "color": "linear-gradient(135deg,#0d9488,#0f766e,#09090b)"},
    {"id": "endo_mb2", "course": "BDS", "subject": "Endodontics", "title": "Maxillary Molar MB2", "subtitle": "Access Cavity & Working Length", "tag": "ENDODONTICS", "color": "linear-gradient(135deg,#0ea5e9,#0369a1,#18181b)"},
    {"id": "perio_pdl", "course": "BDS", "subject": "Periodontology", "title": "PDL Fiber Groups", "subtitle": "Oblique & Transseptal", "tag": "PERIO", "color": "linear-gradient(135deg,#06b6d4,#155e75,#18181b)"},
    {"id": "prostho_cd", "course": "BDS", "subject": "Prosthodontics", "title": "Complete Denture Seal", "subtitle": "Retention & Ah-Line", "tag": "PROSTHO", "color": "linear-gradient(135deg,#3b82f6,#1d4ed8,#09090b)"},
    {"id": "brachial_plexus", "course": "BPT", "subject": "Neuro Physiotherapy", "title": "Brachial Plexus & Palsies", "subtitle": "Erb's vs Klumpke's", "tag": "NEURO PT", "color": "linear-gradient(135deg,#10b981,#065f46,#09090b)"},
    {"id": "gait_cycle", "course": "BPT", "subject": "Biomechanics", "title": "Human Gait Cycle", "subtitle": "60% Stance / 40% Swing", "tag": "BIOMECHANICS", "color": "linear-gradient(135deg,#059669,#047857,#09090b)"},
    {"id": "knee_acl", "course": "BPT", "subject": "Ortho Physiotherapy", "title": "Knee ACL & Lachman", "subtitle": "Screw-Home & Rehab", "tag": "ORTHO PT", "color": "linear-gradient(135deg,#14b8a6,#0d9488,#09090b)"},
    {"id": "tens_gate", "course": "BPT", "subject": "Electrotherapy", "title": "TENS & Pain Gate Theory", "subtitle": "A-beta vs Endorphins", "tag": "ELECTROTHERAPY", "color": "linear-gradient(135deg,#2dd4bf,#115e59,#18181b)"},
    {"id": "postural_drainage", "course": "BPT", "subject": "Cardiopulmonary PT", "title": "Postural Drainage", "subtitle": "Lung Segment Positions", "tag": "CARDIO PT", "color": "linear-gradient(135deg,#34d399,#064e3b,#09090b)"},
    {"id": "scapular_rhythm", "course": "BPT", "subject": "Kinesiology", "title": "Scapulohumeral Rhythm", "subtitle": "2:1 GH:ST Force Couple", "tag": "KINESIOLOGY", "color": "linear-gradient(135deg,#22c55e,#14532d,#09090b)"},
]


def query_instant_mcqs(course: str = "ALL", query: str = "", subject: str = "", limit: int = 16) -> list[dict[str, Any]]:
    """Return matching instant MCQs in <5ms."""
    c = course.upper()
    q = query.strip().lower()
    sub = subject.strip().lower()
    items = [m for m in INSTANT_MCQ_BANK if c == "ALL" or m["course"] == c]
    if sub and not sub.startswith("all "):
        sub_filtered = [m for m in items if sub in m["subject"].lower()]
        if sub_filtered:
            items = sub_filtered
    if q:
        filtered = [
            m
            for m in items
            if q in m["topic"].lower() or q in m["subject"].lower() or q in m["question"].lower()
        ]
        if filtered:
            items = filtered
    return items[:limit]
