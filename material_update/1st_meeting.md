Objective: The objective of this report is to clearly address points and methodology in our weekly meeting update and discussion during the bi-weekly meeting.

Data distribution
Age : 15 - 18 include Grade 10, Grade 11,and Grade 12 distributed equally.
Gender 50% Female, 50% Male
Hometown: Rural areas
How many words: 120 - 150 words per minutes
Recording pipelines for participant
HTTPS recorder => authenticated backend => private cloud storage
The pronunciation script is randomized from 5 error categories and participants are instructed to read naturally like in their daily conversations
We structure the recording pipeline into each block, each participant will read 60 sentences, divided into 6 blocks.
 During the recording session for each block, the sentence is going to be highlighted and participants have 8 seconds to read the sentence and then wait 5 seconds before the next sentence. 
 At the end of each block, the recording audio file is scrutinized and verified before upload to the private cloud storage. The audio file will be downloaded for data preprocessing later.
About the deployment, we want to consult whether the deployment on cloud cost, we intended to use Firebase to host the HTTPS website and Google Cloud(Cloud Run) to run the backend and hold the test recordings, can be supported.

Unique pronunciation script
As the data collection process can be limited, we aim for data diversity so each participant has a unique 60 sentences within 5 categories. As the amount of pronunciation scripts is large, we intended to use LLM to help us generate pronunciation sentences combined with human verification. We strictly enforce the criteria gates into the LLM and add context to the LLM to closely generate the sentences aimed for specific error types.
Below are the 5 common pronunciation errors we aim for:
Category 1: Dental Fricatives ( Âm xát răng)
Target phonemes: /θ/ (voiceless 'th') and /ð/ (voiced 'th') in onset or medial positions.
Error context: "Vietnamese lacks these sounds. Speakers typically stop them to /t/ or /d/, or replace them with /s/ or /z/."
Category 2: Final Voicing ( Âm cuối)
Target Phonemes: Final voiced codas, specifically /ɡ/, /d/, /v/, and /z/.
Error context: "Vietnamese syllable-final consonants are restricted to unreleased voiceless stops. Speakers frequently devoice, drop, or leave these English codas unreleased."
Category 3: Sibilants ( Âm xuýt)
Target phonemes: /s/, /z/, /ʃ/ (sh), /ʒ/ (zh), /tʃ/ (ch), and /dʒ/ (j).
Error context: "Vietnamese lacks a stable voiced/voiceless sibilant contrast in coda positions. Word-final /s/ and /z/ are frequently devoiced or dropped, and /s/ is often confused with /ʃ/."
Category 4: Consonant Clusters (Cụm phụ âm)
Target phonemes: Onset clusters (e.g., /st/, /pl/, /tr/) and coda clusters (e.g., /sk/, /kt/).
Error context: "Vietnamese phonotactics do not permit consonant clusters. Learners simplify English clusters through consonant deletion or vowel epenthesis (inserting a schwa)."
Category 5: Tense/Lax Vowels ( Nguyên âm căng/lỏng)
Target phonemes:  Tense/lax minimal pairs, specifically /iː/ vs /ɪ/ and /æ/ vs /ɛ/.
Error context: "Vietnamese monophthongs do not carry a tense/lax contrast. Speakers frequently neutralize minimal pairs like sheep/ship or pan/pen, making them sound identical."



