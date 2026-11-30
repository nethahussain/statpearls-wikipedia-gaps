"""Specialty rules for StatPearls articles.

An article gets a specialty when
  * its TITLE matches the specialty's title pattern, or
  * its ABSTRACT uses at least `min` different terms from the specialty's term list, or
  * the matched Wikipedia article has that 'health specialty' (P1995) on Wikidata, or
  * its StatPearls type / section layout says so (basic sciences, pharmacology).
An article can have several specialties. Everything here is plain pattern matching:
edit the lists and run 3_build.py again.
"""
import re

# key, label, part of the "General (internal) medicine" umbrella?
SPECIALTIES = [
    ("general-medicine", "General (internal) medicine", False),
    ("cardiology", "Cardiology", True),
    ("pulmonology", "Pulmonology", True),
    ("gastroenterology", "Gastroenterology and hepatology", True),
    ("nephrology", "Nephrology", True),
    ("endocrinology", "Endocrinology and diabetes", True),
    ("hematology", "Hematology", True),
    ("infectious", "Infectious diseases", True),
    ("rheumatology", "Rheumatology", True),
    ("allergy", "Allergy and immunology", True),
    ("geriatrics", "Geriatrics", True),
    ("radiology", "Radiology and nuclear medicine", False),
    ("oncology", "Oncology", False),
    ("neurology", "Neurology", False),
    ("psychiatry", "Psychiatry and psychology", False),
    ("dermatology", "Dermatology", False),
    ("pediatrics", "Pediatrics", False),
    ("obgyn", "Obstetrics and gynecology", False),
    ("emergency", "Emergency medicine", False),
    ("critical-care", "Critical care", False),
    ("anesthesiology", "Anesthesiology and pain", False),
    ("surgery", "General surgery", False),
    ("orthopedics", "Orthopedics", False),
    ("neurosurgery", "Neurosurgery", False),
    ("ctvs", "Cardiothoracic and vascular surgery", False),
    ("plastic", "Plastic surgery", False),
    ("urology", "Urology", False),
    ("ophthalmology", "Ophthalmology", False),
    ("ent", "Otolaryngology (ENT)", False),
    ("dental", "Dentistry and oral surgery", False),
    ("pmr", "Rehabilitation and sports medicine", False),
    ("pathology", "Pathology and laboratory medicine", False),
    ("pharmacology", "Pharmacology", False),
    ("toxicology", "Toxicology", False),
    ("genetics", "Medical genetics", False),
    ("public-health", "Public health, research and practice", False),
    ("basic", "Anatomy and basic sciences", False),
]
UMBRELLA = "general-medicine"
UMBRELLA_MEMBERS = [k for k, _, m in SPECIALTIES if m]

# key: (title pattern, abstract terms, how many different abstract terms are needed)
# Patterns are case-insensitive unless they contain (?-i:...) for acronyms such as CT and PET.
RULES = {
    "general-medicine": (
        r"\b(internal medicine|primary care|family medicine|general practice|fever|fatigue|edema|weight loss|"
        r"obesity|malnutrition|nutrition\w*|vitamin\w*|metabolic syndrome|hypertens\w*|dehydration|polypharmacy)\b",
        ["internist", "primary care", "internal medicine", "family physician", "general practitioner"], 2),
    "cardiology": (
        r"\b(cardi(ac|o\w*)|heart|coronary|myocard\w*|atrial|atrioventricular|ventricular|arrhythmi\w*|tachycardia\w*|"
        r"bradycardia|angina|aort\w*|mitral|tricuspid|endocarditis|pericard\w*|hypertens\w*|hypotension|"
        r"electrocardio\w*|echocardio\w*|heart failure|fibrillation|flutter|pacemaker\w*|defibrillat\w*|"
        r"angioplast\w*|stent\w*|brugada|long qt|murmur\w*|dyslipidemia|hyperlipidemia|hypercholesterol\w*|"
        r"cholesterol|statin\w*|antiarrhythmic\w*|antihypertensive\w*|beta.?blocker\w*|syncope|atheroscler\w*|"
        r"(?-i:ECG|EKG|STEMI|NSTEMI))\b",
        ["cardiologist", "cardiac", "myocardial", "coronary", "heart failure", "arrhythmia", "echocardiogra",
         "electrocardiogra", "cardiovascular"], 3),
    "pulmonology": (
        r"\b(pulmon\w*|lung\w*|respirat\w*|bronch\w*|asthma\w*|pneumon\w*|pleur\w*|pneumothorax|emphysema|"
        r"sarcoidosis|cystic fibrosis|sleep apnea|spiromet\w*|trachea\w*|hypox\w*|hypercapn\w*|cough|dyspnea|"
        r"hemoptysis|inhal\w*|thoracentesis|alveol\w*|atelectasis|(?-i:COPD|ARDS))\b",
        ["pulmonologist", "pulmonary", "respiratory", "lung", "bronch", "pleural", "airway"], 3),
    "gastroenterology": (
        r"\b(gastr\w*|esophag\w*|intestin\w*|bowel|colon\w*|colitis|crohn\w*|hepat\w*|liver|biliary|bile|"
        r"gallbladder|gallstone\w*|cholecyst\w*|cholang\w*|choledoch\w*|pancrea\w*|cirrhosis|ascites|dyspepsia|"
        r"peptic|reflux|diarrhea|constipation|celiac|hemorrhoid\w*|anal|anorectal|rect(al|um)|endoscop\w*|"
        r"colonoscop\w*|jaundice|dysphagia|duoden\w*|ileus|ileal|jejun\w*|proton pump|antacid\w*|laxative\w*|"
        r"(?-i:GERD|ERCP|IBS|IBD))\b",
        ["gastroenterologist", "hepatologist", "gastrointestinal", "hepatic", "liver", "bowel", "endoscop",
         "esophag", "pancrea"], 3),
    "nephrology": (
        r"\b(renal|kidney\w*|nephr\w*|glomerul\w*|dialysis|hemodialysis|urem\w*|proteinuria|electrolyte\w*|"
        r"hyponatremia|hypernatremia|hypokalemia|hyperkalemia|hypomagnesemia|hypermagnesemia|acidosis|alkalosis|"
        r"acid.base|creatinine|diuretic\w*|azotemia|(?-i:GFR|CKD|AKI))\b",
        ["nephrologist", "renal", "kidney", "dialysis", "glomerular", "electrolyte"], 3),
    "endocrinology": (
        r"\b(endocrin\w*|diabet\w*|insulin\w*|thyroid\w*|hypothyroid\w*|hyperthyroid\w*|thyrotoxic\w*|adrenal\w*|"
        r"pituitar\w*|parathyroid\w*|hyperparathyroid\w*|hypoparathyroid\w*|cushing\w*|addison\w*|acromegaly|"
        r"prolactin\w*|hypoglyc\w*|hyperglyc\w*|ketoacidosis|metformin|sulfonylurea\w*|hormon\w*|testosterone|"
        r"estrogen\w*|cortisol|aldosteron\w*|goiter|osteoporosis|hypocalcemia|hypercalcemia|pheochromocytoma|"
        r"hypogonadism|gonadotropin\w*|glucagon\w*|glucocorticoid\w*|corticosteroid\w*)\b",
        ["endocrinologist", "endocrine", "hormone", "thyroid", "diabetes", "insulin", "pituitary", "adrenal"], 3),
    "hematology": (
        r"\b(hemat(olog\w*|opoie\w*)|anemia\w*|leukemia\w*|lymphoma\w*|myeloma|thrombocyt\w*|platelet\w*|coagul\w*|"
        r"anticoagul\w*|hemophilia|thalassemia\w*|sickle|transfusion\w*|von willebrand|neutropenia|polycythemia|"
        r"myelodysplas\w*|myeloprolif\w*|thrombo(sis|philia|embol\w*|lytic\w*)|heparin\w*|warfarin|hemoly\w*|"
        r"bone marrow|hemoglobin\w*|erythrocyt\w*|leukocyt\w*|pancytopenia|blood (bank\w*|product\w*|group\w*|typing)|"
        r"(?-i:DVT|DIC|ITP|TTP))\b",
        ["hematologist", "hematolog", "anemia", "platelet", "coagulation", "bone marrow", "thrombo"], 3),
    "infectious": (
        r"\b(infect\w*|bacteri\w*|vir(us|uses|al)|fung(al|us|i)|parasit\w*|sepsis|septic|antibiotic\w*|antimicrobial\w*|"
        r"antiviral\w*|antifungal\w*|tubercul\w*|malaria\w*|syphilis|viral hepatitis|hepatitis [A-E]|herpes\w*|"
        r"influenza|coronavirus|"
        r"mening(itis|ococc\w*)|abscess\w*|cellulitis|vaccin\w*|immuniz\w*|staphyl\w*|strepto\w*|candid\w*|lyme|"
        r"rabies|leprosy|cholera|typhoid|dengue|zika|ebola|helminth\w*|\w*worm\w*|giardia\w*|amebi\w*|toxoplasm\w*|"
        r"pneumocystis|osteomyelitis|endocarditis|penicillin\w*|cephalosporin\w*|\w+(cillin|mycin|floxacin|cycline|"
        r"penem|vir)|gonorrh\w*|chlamydia\w*|salmonell\w*|shigell\w*|klebsiell\w*|legionell\w*|bordetell\w*|"
        r"brucell\w*|bartonell\w*|rubella|varicella|measles|mumps|pertussis|clostrid\w*|pseudomonas|escherichia|"
        r"mycobacteri\w*|aspergill\w*|cryptococc\w*|histoplasm\w*|(?-i:HIV|AIDS|COVID|MRSA|HPV|STI|UTI))\b",
        ["infectious disease", "infection", "pathogen", "antibiotic", "bacteri", "virus", "antimicrobial",
         "transmission"], 3),
    "rheumatology": (
        r"\b(rheumat\w*|arthritis|lupus|vasculitis|gout\w*|scleroderma|systemic sclerosis|sjogren\w*|"
        r"spondyl(itis|oarthr\w*)|fibromyalgia|polymyalgia|myositis|dermatomyositis|polymyositis|behcet\w*|"
        r"connective tissue|autoimmun\w*|antiphospholipid|osteoarthritis|arteritis|polyarteritis|"
        r"(?-i:ANCA|SLE|DMARD\w*))\b",
        ["rheumatologist", "rheumat", "autoimmune", "arthritis", "connective tissue"], 2),
    "allergy": (
        r"\b(allerg\w*|immunodeficien\w*|immunolog\w*|immunoglobulin\w*|immunotherap\w*|immunosuppress\w*|"
        r"anaphyla\w*|hypersensitivity|angioedema|atopi\w*|antihistamine\w*|mast cell\w*|eosinophil\w*)\b",
        ["allergist", "immunologist", "allergic", "immune-mediated", "hypersensitivity", "immunodeficiency"], 2),
    "geriatrics": (
        r"\b(geriatric\w*|elder\w*|older adult\w*|aging|ageing|frailty|falls?)\b",
        ["geriatrician", "older adults", "elderly", "geriatric"], 2),
    "radiology": (
        r"\b(radiolog\w*|radiograph\w*|x-?rays?|imaging|computed tomograph\w*|magnetic resonance|ultrasound\w*|"
        r"ultrasonograph\w*|sonograph\w*|doppler|echocardiogra\w*|nuclear medicine|scintigra\w*|scan|scans|scanning|"
        r"fluoroscop\w*|angiogra\w*|arteriogra\w*|mammogra\w*|contrast (agent\w*|media|medium|material\w*|induced|"
        r"enhanced|reaction\w*)|radiocontrast|radiation|radionuclide\w*|radioisotope\w*|radiotracer\w*|"
        r"radiopharmaceutical\w*|interventional|emboli[sz]ation|venogra\w*|cystogra\w*|cystourethrogra\w*|"
        r"urogra\w*|pyelogra\w*|myelogra\w*|arthrogra\w*|cholangiogra\w*|hysterosalpingogra\w*|sialogra\w*|"
        r"barium|densitometry|sestamibi|technetium|gadolinium|iodine-?131|thallium-?201|fluorodeoxyglucose|"
        r"elastograph\w*|tomosynthesis|radiofrequency ablation|image.guided|dosimet\w*|collimat\w*|"
        r"(?-i:CT|MRI|MRA|MRCP|PET|SPECT|POCUS|DEXA|DXA|FAST|HIDA|MUGA|PACS|DICOM|TIPS))\b",
        ["radiologist", "radiolog", "imaging modalit", "imaging technique", "imaging finding", "nuclear medicine",
         "radiotracer", "radiopharmaceutical", "sonograph", "fluoroscop", "image-guided", "radiograph",
         "computed tomography", "magnetic resonance imaging", "ultrasonograph", "interventional radiolog",
         "radiation dose", "contrast"], 5),
    "oncology": (
        r"\b(cancer\w*|carcinoma\w*|tumou?rs?|neoplas\w*|\w*sarcoma\w*|lymphoma\w*|leukemia\w*|melanoma\w*|"
        r"metasta\w*|oncolog\w*|chemotherap\w*|malignan\w*|\w*adenoma\w*|\w*glioma\w*|\w*blastoma\w*|myeloma|"
        r"mesothelioma|seminoma|teratoma\w*|adenocarcinoma\w*|radiotherapy|radiation therapy|brachytherapy|"
        r"antineoplastic\w*|\w+(mab|tinib)|carcinoid|paraneoplastic)\b",
        ["oncologist", "malignan", "tumor", "cancer", "chemotherapy", "metasta", "neoplasm"], 3),
    "neurology": (
        r"\b(neurolog\w*|neuropath\w*|neuro\w*|brain\w*|cerebr\w*|cerebell\w*|stroke\w*|seizure\w*|epilep\w*|"
        r"headache\w*|migraine\w*|parkinson\w*|dementia\w*|alzheimer\w*|multiple sclerosis|myasthenia|"
        r"encephal\w*|mening\w*|spinal cord|pals(y|ies)|paralysis|tremor\w*|dystonia|ataxia\w*|aphasia|coma|"
        r"concussion|nerves?|radiculopath\w*|myelopath\w*|myelitis|guillain\w*|huntington\w*|motor neuron\w*|"
        r"electroencephalogra\w*|electromyogra\w*|cranial|anticonvulsant\w*|antiepileptic\w*|chorea|neuralgia|"
        r"dysarthria|hemipar\w*|hemipleg\w*|(?-i:EEG|ALS|TIA))\b",
        ["neurologist", "neurolog", "seizure", "stroke", "cerebral", "neuropathy", "central nervous system"], 3),
    "psychiatry": (
        r"\b(psychiat\w*|psycho(sis|tic|therap\w*|log\w*|social)|depress\w*|anxiety|bipolar|schizo\w*|mania|"
        r"suicid\w*|personality disorder\w*|addiction\w*|substance use|alcohol use|alcoholi\w*|withdrawal|autism\w*|"
        r"eating disorder\w*|anorexia nervosa|bulimia|stress disorder\w*|obsessive\w*|phobia\w*|panic|delirium|"
        r"antidepress\w*|antipsychotic\w*|benzodiazepine\w*|cognitive behavio\w*|mental|insomnia|grief|"
        r"hallucinat\w*|delusion\w*|dissociat\w*|somatic symptom|(?-i:ADHD|PTSD|OCD|SSRI\w*))\b",
        ["psychiatrist", "psychiatric", "mental health", "psycholog", "psychotherapy"], 2),
    "dermatology": (
        r"\b(dermat\w*|skin|cutaneous|rash\w*|eczema\w*|psoriasis|acne|melanoma|nev(us|i)|urticaria|pruritus|"
        r"alopecia|hair|nails?|warts?|scabies|tinea|pemphig\w*|lichen|erythema|keratos(is|es)|vitiligo|rosacea|"
        r"blister\w*|bullous|impetigo|hidradenitis|seborrh\w*|ichthyosis|hyperhidrosis|melasma|folliculitis|"
        r"sunscreen\w*|mohs|basal cell|squamous cell|pityriasis|molluscum|pigment\w*)\b",
        ["dermatologist", "dermatolog", "skin", "cutaneous", "lesions"], 3),
    "pediatrics": (
        r"\b(pediatric\w*|paediatric\w*|child\w*|infant\w*|neonat\w*|newborn\w*|adolescen\w*|congenital|kawasaki|"
        r"croup|bronchiolitis|birth|preterm|prematur\w*|toddler\w*|juvenile)\b",
        ["pediatrician", "pediatric", "children", "infants", "neonatal", "childhood"], 3),
    "obgyn": (
        r"\b(obstet\w*|gyneco\w*|pregnan\w*|prenatal|antenatal|postpartum|peripartum|labor|delivery|cesarean|"
        r"uter(us|ine)\w*|ovar\w*|vagin\w*|vulv\w*|menstru\w*|menopaus\w*|contracepti\w*|infertility|endometri\w*|"
        r"placent\w*|fetal|fetus|eclampsia|preeclampsia|amnio\w*|miscarriage|abortion|breastfeeding|lactation|"
        r"hysterectomy|pap smear|polycystic ovar\w*|gestational|ectopic|episiotomy|pelvic (floor|inflammatory|organ)|"
        r"breast\w*|cervical (cancer|insufficiency|cerclage|intraepithelial)|amenorrhea|dysmenorrhea|"
        r"oral contraceptive\w*|(?-i:PCOS|IUD))\b",
        ["obstetrician", "gynecolog", "obstetric", "pregnancy", "pregnant", "fetal"], 3),
    "emergency": (
        r"\b(emergenc\w*|trauma\w*|resuscitation|cardiac arrest|shock|poisoning\w*|overdose|triage|prehospital|"
        r"burns?|drowning|hypothermia|heat stroke|heatstroke|anaphyla\w*|envenomation\w*|bites?|stings?|"
        r"laceration\w*|foreign bod(y|ies)|acute abdomen|tourniquet\w*|intubation|airway management|"
        r"blast|gunshot|stab|disaster\w*|mass casualty|(?-i:EMS|CPR|ACLS|ATLS))\b",
        ["emergency department", "emergency medicine", "emergency physician", "resuscitation",
         "life-threatening", "emergency"], 3),
    "critical-care": (
        r"\b(critical care|intensive care|mechanical ventilation|ventilator\w*|septic shock|vasopressor\w*|"
        r"extracorporeal|hemodynamic\w*|central (line\w*|venous)|arterial line\w*|tracheostomy|critically ill|"
        r"(?-i:ICU|ECMO|ARDS))\b",
        ["intensivist", "intensive care", "critical care", "critically ill", "mechanical ventilation"], 2),
    "anesthesiology": (
        r"\b(anesth\w*|anaesth\w*|analges\w*|nerve block\w*|blocks?|epidural|sedation|laryngoscop\w*|propofol|"
        r"ketamine|opioid\w*|neuromuscular block\w*|pain (management|medicine)|chronic pain|perioperative|"
        r"preoperative|malignant hyperthermia|intubation|extubation)\b",
        ["anesthesiologist", "anesthesia", "anesthetic", "perioperative", "analgesia"], 3),
    "surgery": (
        r"\b(surg\w*|\w+ectom(y|ies)|\w+otom(y|ies)|\w+ostom(y|ies)|\w+plast(y|ies)|\w+pexy|laparoscop\w*|hernia\w*|"
        r"appendic\w*|anastomos\w*|incision\w*|sutur\w*|resection\w*|transplant\w*|bariatric|wound\w*|drain\w*|"
        r"debridement|grafts?|operative|postoperative)\b",
        ["surgeon", "surgical", "surgery", "operative", "postoperative"], 4),
    "orthopedics": (
        r"\b(orthop\w*|fracture\w*|dislocation\w*|bones?|joints?|knee|hip|shoulder|elbow|wrist|ankle|foot|hand|"
        r"spine|spinal|vertebra\w*|ligament\w*|tendon\w*|tendin\w*|menisc\w*|rotator cuff|arthroplast\w*|"
        r"arthroscop\w*|osteo\w*|scoliosis|carpal|tarsal|femur|femoral neck|tibia\w*|fibula\w*|humer\w*|clavic\w*|"
        r"scapula\w*|casts?|splint\w*|sprain\w*|bursitis|musculoskeletal|amputation\w*|compartment syndrome|"
        r"metatarsal\w*|metacarpal\w*|phalan\w*|patell\w*|acetabul\w*|achilles|plantar)\b",
        ["orthopedic", "orthopaedic", "fracture", "musculoskeletal", "orthopedist"], 2),
    "neurosurgery": (
        r"\b(neurosurg\w*|craniotom\w*|craniectom\w*|shunt\w*|hydrocephalus|laminectom\w*|discectom\w*|"
        r"spinal fusion|intracranial|subdural|epidural hematoma|chiari|meningioma\w*|burr hole\w*|"
        r"deep brain stimulation|subarachnoid|cerebral aneurysm\w*)\b",
        ["neurosurgeon", "neurosurg"], 1),
    "ctvs": (
        r"\b(bypass|thoracotom\w*|thoracic surgery|lobectom\w*|pneumonectom\w*|valve (replacement|repair)|"
        r"aneurysm\w*|endarterectom\w*|vascular|varicose|peripheral arter\w*|aortic dissection|limb ischemia|"
        r"arteriovenous|thrombectom\w*|embolectom\w*|heart transplant\w*|cardioplegia|sternotom\w*|claudication|"
        r"venous insufficiency|(?-i:CABG|TAVR|EVAR))\b",
        ["vascular surgeon", "cardiothoracic", "cardiac surgeon", "thoracic surgeon", "vascular surgery"], 1),
    "plastic": (
        r"\b(plastic|cosmetic|aesthetic|rhinoplast\w*|blepharoplast\w*|facelift\w*|rhytidectom\w*|liposuction|"
        r"breast (augmentation|reduction|reconstruction|implant\w*)|flaps?|skin graft\w*|botulinum|fillers?|scars?|"
        r"cleft|abdominoplast\w*|otoplast\w*|mastopexy|hair transplant\w*|keloid\w*)\b",
        ["plastic surgeon", "cosmetic", "aesthetic", "reconstructive"], 2),
    "urology": (
        r"\b(urolog\w*|urin\w*|bladder|prostat\w*|testi\w*|scrot\w*|penile|penis|urethr\w*|ureter\w*|"
        r"nephrolithiasis|urolithiasis|incontinence|erectile|vasectom\w*|circumcision|hydrocele|varicocele|"
        r"cystoscop\w*|hematuria|phimosis|paraphimosis|priapism|epididym\w*|cystitis|pyelonephritis|"
        r"(?-i:BPH|TURP))\b",
        ["urologist", "urolog", "urinary tract", "bladder", "prostate"], 2),
    "ophthalmology": (
        r"\b(ophthalm\w*|eyes?|ocular|retin\w*|cornea\w*|glaucoma\w*|cataract\w*|uveitis|conjunctiv\w*|optic\w*|"
        r"vision|visual|macula\w*|strabismus|amblyopia|myopia|hyperopia|astigmatism|presbyopia|lens(es)?|"
        r"intraocular|orbit\w*|eyelid\w*|blephar\w*|lacrimal|keratitis|kerato\w*|vitre\w*|iris|pupil\w*|diplopia|"
        r"nystagmus|refracti\w*|scler(a|itis)|tonometry|fundus\w*|ptosis|choroid\w*|esotropia|exotropia)\b",
        ["ophthalmologist", "ophthalm", "ocular", "retinal", "visual acuity", "cornea"], 2),
    "ent": (
        r"\b(otolaryng\w*|ears?|hearing|otitis|tinnitus|vertigo|nasal|nose|sinus\w*|rhin\w*|throat|pharyn\w*|"
        r"laryn\w*|tonsil\w*|adenoid\w*|voice|vocal|epistaxis|cochlea\w*|tympan\w*|mastoid\w*|tracheostomy|"
        r"salivary|parotid\w*|neck dissection|dysphonia|audiogra\w*|audiolog\w*|deafness|otosclerosis|"
        r"cholesteatoma|epiglott\w*|vestibular)\b",
        ["otolaryngologist", "otolaryngolog", "hearing loss", "audiolog"], 1),
    "dental": (
        r"\b(dent(al|ist\w*|ures?)|tooth|teeth|oral|periodont\w*|endodont\w*|orthodont\w*|gingiv\w*|caries|"
        r"mandib\w*|maxill\w*|temporomandibular|jaw|pulp\w*|odontogenic|stomatitis|tongue|palate|mouth)\b",
        ["dentist", "dental", "oral cavity", "oral health"], 2),
    "pmr": (
        r"\b(rehabilitat\w*|physical therap\w*|physiotherap\w*|occupational therap\w*|prosthe\w*|orthos(is|es)|"
        r"orthotic\w*|gait|spasticity|wheelchair\w*|exercise\w*|sports?|athlet\w*|electrodiagnostic|"
        r"range of motion|massage|manipulat\w*|osteopathic|taping|crutch\w*|canes?|walkers?|stretching)\b",
        ["physiatrist", "rehabilitation", "physical therap", "occupational therap", "sports medicine"], 2),
    "pathology": (
        r"\b(patholog\w*|histolog\w*|histopatholog\w*|biops(y|ies)|cytolog\w*|stain\w*|immunohistochem\w*|"
        r"laborator\w*|assays?|urinalysis|cultures?|microscop\w*|specimen\w*|autopsy|flow cytometry|western blot|"
        r"electrophoresis|clinical chemistry|blood (test\w*|smear\w*|count)|aminotransferase\w*|thromboplastin|"
        r"prothrombin|bilirubin|troponin\w*|d-dimer|serum|plasma|antibod(y|ies)|antigen\w*|function tests?|"
        r"tolerance test\w*|(?-i:PCR|ELISA|CBC))\b",
        ["pathologist", "laboratory", "specimen", "histolog", "biopsy", "assay"], 3),
    "pharmacology": (
        r"\b(pharmacolog\w*|pharmacokinetic\w*|pharmacodynamic\w*|drugs?|medication\w*|dosing|inhibitors?|"
        r"agonists?|antagonists?|blockers?|pharmac(y|ist\w*))\b",
        [], 99),
    "toxicology": (
        r"\b(toxic\w*|poison\w*|overdose|envenomation\w*|venom\w*|intoxication|antidote\w*|exposure)\b",
        ["toxicologist", "poison control", "toxicity", "poisoning"], 2),
    "genetics": (
        r"\b(genetic\w*|genes?|chromosom\w*|mutation\w*|trisom\w*|inherit\w*|hereditary|karyotyp\w*|mendelian|"
        r"autosomal|x-linked|genom\w*|(?-i:DNA|RNA))\b",
        ["geneticist", "genetic counseling", "autosomal", "chromosome", "inherited", "mutation"], 3),
    "public-health": (
        r"\b(epidemiolog\w*|statistic\w*|biostatistic\w*|public health|screening|health ?care|health (policy|system\w*|"
        r"insurance|literacy|disparit\w*|promotion|equity)|quality (improvement|assurance|management)|"
        r"patient safety|ethic\w*|legal|law|laws|act|consent|confidential\w*|malpractice|research|study design\w*|"
        r"trials?|bias|p values?|hypothesis|sensitivity|specificity|incidence|prevalence|leadership|"
        r"communication|education|teaching|simulation|training|documentation|medicare|medicaid|"
        r"interprofessional|nursing|(?-i:HIPAA|EMTALA|OSHA))\b",
        ["public health", "health policy", "health care system", "study design", "statistical"], 2),
}

# Phrases taken out of a title before it is tested, so that radiotherapy is not filed under radiology
TITLE_IGNORE = {
    "radiology": r"radiation (therapy|oncology|necrosis|dermatitis|proctitis|enteritis|pneumonitis|cystitis|"
                 r"retinopathy|syndrome|sickness)|superficial radiation|ultrasound therapy|therapeutic ultrasound",
    "infectious": r"autoimmune hepatitis|alcoholic hepatitis",
}
# An abstract only counts when it also uses one of these core terms
ABSTRACT_CORE = {
    "radiology": ["radiologist", "radiolog", "imaging finding", "imaging modalit", "imaging technique",
                  "nuclear medicine", "interventional radiolog", "image-guided", "sonograph"],
}

# 'health specialty' labels on Wikidata -> specialty key
WIKIDATA = {
    "internal medicine": "general-medicine", "family medicine": "general-medicine", "general practice": "general-medicine",
    "cardiology": "cardiology", "angiology": "cardiology",
    "pulmonology": "pulmonology", "sleep medicine": "pulmonology",
    "gastroenterology": "gastroenterology", "hepatology": "gastroenterology",
    "nephrology": "nephrology",
    "endocrinology": "endocrinology", "diabetology": "endocrinology",
    "hematology": "hematology",
    "infectious diseases": "infectious", "parasitology": "infectious", "helminthologist": "infectious",
    "tropical medicine": "infectious",
    "rheumatology": "rheumatology",
    "immunology": "allergy", "allergology": "allergy",
    "geriatrics": "geriatrics",
    "radiology": "radiology", "interventional radiology": "radiology", "nuclear medicine": "radiology",
    "interventional neuroradiology": "radiology", "neuroradiology": "radiology",
    "oncology": "oncology", "gynecologic oncology": "oncology", "neurooncology": "oncology",
    "neurology": "neurology", "epileptology": "neurology", "neuromuscular medicine": "neurology",
    "psychiatry": "psychiatry", "clinical psychology": "psychiatry", "psychology": "psychiatry",
    "neuropsychology": "psychiatry", "psychotherapy": "psychiatry", "narcology": "psychiatry",
    "addiction medicine": "psychiatry", "child and adolescent psychiatry": "psychiatry",
    "neuropsychiatry": "psychiatry",
    "dermatology": "dermatology",
    "pediatrics": "pediatrics", "neonatology": "pediatrics",
    "gynaecology": "obgyn", "obstetrics": "obgyn", "obstetrics and gynaecology": "obgyn", "midwifery": "obgyn",
    "maternal-fetal medicine": "obgyn", "urogynecology": "obgyn",
    "reproductive endocrinology and infertility": "obgyn",
    "emergency medicine": "emergency", "traumatology": "emergency",
    "intensive care medicine": "critical-care",
    "anaesthesiology": "anesthesiology", "anaesthesia": "anesthesiology",
    "general surgery": "surgery", "surgery": "surgery", "digestive system surgery": "surgery",
    "orthopedics": "orthopedics", "orthopedic surgery": "orthopedics", "podiatry": "orthopedics",
    "hand surgery": "orthopedics",
    "neurosurgery": "neurosurgery",
    "vascular surgery": "ctvs", "thoracic surgery": "ctvs", "cardiac surgery": "ctvs",
    "plastic surgery": "plastic",
    "urology": "urology", "andrology": "urology",
    "ophthalmology": "ophthalmology", "optometry": "ophthalmology",
    "otolaryngology": "ent", "audiology": "ent", "speech-language pathology": "ent",
    "dentistry": "dental", "oral and maxillofacial surgery": "dental", "oral medicine": "dental",
    "periodontology": "dental", "orthodontics": "dental",
    "physical medicine and rehabilitation": "pmr", "occupational therapy": "pmr", "sports medicine": "pmr",
    "pathology": "pathology",
    "toxicology": "toxicology", "medical toxicology": "toxicology",
    "medical genetics": "genetics", "genetics": "genetics",
    "epidemiology": "public-health", "occupational medicine": "public-health", "nutrition": "general-medicine",
}

BASIC_TYPES = {"Anatomy", "Neuroanatomy", "Physiology", "Biochemistry", "Histology", "Embryology", "Genetics"}
_TITLE = {k: re.compile(v[0], re.I) for k, v in RULES.items()}
_ABS = {k: ([re.compile(re.escape(t), re.I) for t in v[1]], v[2]) for k, v in RULES.items()}
ORDER = [k for k, _, _ in SPECIALTIES]


def classify(title, abstract, kind, sections, wikidata_labels):
    """Return ({specialty key: reason}) in the display order of SPECIALTIES."""
    title = re.sub(r"\s*\((Archived|Nursing)\)", "", title)
    found = {}
    low = (abstract or "").lower()
    for key in RULES:
        t = re.sub(TITLE_IGNORE[key], " ", title, flags=re.I) if key in TITLE_IGNORE else title
        if _TITLE[key].search(t):
            found[key] = "title"
            continue
        terms, need = _ABS[key]
        if abstract and sum(1 for x in terms if x.search(abstract)) >= need \
                and (key not in ABSTRACT_CORE or any(c in low for c in ABSTRACT_CORE[key])):
            found[key] = "abstract"
    for lab in wikidata_labels or []:
        key = WIKIDATA.get(lab.lower())
        if key and key not in found:
            found[key] = "wikidata"
    secs = set(sections or [])
    if "Mechanism of Action" in secs and ({"Administration", "Adverse Effects"} & secs):
        found.setdefault("pharmacology", "sections")
    if kind in BASIC_TYPES:
        found.setdefault("basic", "type")
    if kind in ("Guidance and practice",):
        found.setdefault("public-health", "type")
    if kind == "EMS":
        found.setdefault("emergency", "type")
    if any(k in found for k in UMBRELLA_MEMBERS):
        found.setdefault(UMBRELLA, "subspecialty")
    return {k: found[k] for k in ORDER if k in found}
