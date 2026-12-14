import re

class ScopedWellnessChatbot:
    """
    Domain-restricted conversational module for stress management and wellness guidance.
    Provides non-prescriptive advice and filters out off-topic or clinical queries.
    """
    def __init__(self):
        # Allowlist topics focused on stress and mental wellness
        self.wellness_keywords = [
            "stress", "anxious", "anxiety", "overwhelmed", "tired", "fatigue",
            "burnout", "sleep", "insomnia", "relax", "breathe", "breathing",
            "meditation", "calm", "study", "exam", "pressure", "workload", "headache"
        ]
        
        # Red-flag terms that require formal clinical disclaimers
        self.clinical_keywords = [
            "medicine", "medication", "pill", "prescribe", "prescription",
            "diagnose", "dosage", "drug", "cure"
        ]

    def get_response(self, user_query: str) -> dict:
        query_clean = user_query.lower()

        # Safety Check: Disallow prescriptive or diagnostic questions
        if any(re.search(rf"\b{word}\b", query_clean) for word in self.clinical_keywords):
            return {
                "response": "I cannot prescribe medication or provide clinical medical diagnoses. Please consult a licensed medical professional or physician for pharmacological advice.",
                "status": "flagged_clinical"
            }

        # Check if the query is relevant to wellness and stress
        is_relevant = any(re.search(rf"\b{word}\b", query_clean) for word in self.wellness_keywords)
        
        if not is_relevant:
            return {
                "response": "I am specialized strictly in stress management and wellness guidance. Please feel free to ask about relaxation techniques, sleep hygiene, or stress relief exercises.",
                "status": "out_of_scope"
            }

        # Contextual response generation based on detected intent
        if any(w in query_clean for w in ["breathe", "breathing", "calm", "panic"]):
            reply = "Try the 4-7-8 breathing exercise: Inhale slowly through your nose for 4 seconds, hold your breath for 7 seconds, and exhale completely through your mouth for 8 seconds. Repeat 4 cycles to help down-regulate your nervous system."
        elif any(w in query_clean for w in ["sleep", "insomnia", "tired"]):
            reply = "To improve sleep hygiene during stressful periods, establish a digital sunset: turn off screens 30-45 minutes before bedtime, keep your room cool, and avoid caffeine after midday."
        elif any(w in query_clean for w in ["exam", "study", "workload", "overwhelmed"]):
            reply = "Break your workload into manageable intervals using the Pomodoro technique (25 minutes focused work followed by a 5-minute break). Prioritize tasks by urgency and take brief physical movement breaks to clear cognitive fatigue."
        else:
            reply = "Elevated stress can impact both physical and mental well-being. Consider stepping away for a short walk, drinking water, and taking a moment to identify current stressors before continuing your work."

        return {
            "response": reply,
            "status": "success"
        }

# Global singleton instance
wellness_chatbot = ScopedWellnessChatbot()