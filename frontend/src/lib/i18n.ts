import type { Lang } from "./types";

// Chip keys must match the backend (app/services/analysis.py LIKE_CHIPS / ISSUE_CHIPS).
export const LIKE_KEYS = ["staff", "service", "quality", "price", "speed", "clean"] as const;
export const ISSUE_KEYS = ["staff", "management", "billing", "owner", "food", "waiting", "cleanliness", "price"] as const;
export type LikeKey = (typeof LIKE_KEYS)[number];
export type IssueKey = (typeof ISSUE_KEYS)[number];

export interface CustomerStrings {
  rateTitle: (name: string) => string;
  tapStar: string;
  ratingLabels: [string, string, string, string, string];
  likedTitle: string;
  likes: Record<LikeKey, string>;
  extraLabel: string;
  showOptions: string;
  loadingOptions: string;
  pickOne: string;
  writeOwn: string;
  aiHelp: string;
  yourReview: string;
  postOnGoogle: string;
  postHint: string;
  thanksGoogle: string;
  noGoogleLink: string;
  issuesTitle: string;
  issues: Record<IssueKey, string>;
  sendToOwner: string;
  sentTitle: (label: string) => string;
  alsoGoogle: string;
}

export const LANG_NAMES: Record<Lang, string> = { en: "English", hi: "हिन्दी", bn: "বাংলা" };

export const STRINGS: Record<Lang, CustomerStrings> = {
  en: {
    rateTitle: (n) => `How was your visit to ${n}?`,
    tapStar: "Tap a star to rate",
    ratingLabels: ["Poor", "Below average", "Okay", "Good", "Excellent"],
    likedTitle: "What did you like?",
    likes: { staff: "Friendly staff", service: "Good service", quality: "Good quality", price: "Fair prices", speed: "Quick service", clean: "Clean place" },
    extraLabel: "Anything else? (optional)",
    showOptions: "Show review options",
    loadingOptions: "Getting options…",
    pickOne: "Pick one. You can edit it.",
    writeOwn: "Write my own",
    aiHelp: "Get AI suggestions from what I wrote",
    yourReview: "Your review",
    postOnGoogle: "Copy & post on Google",
    postHint: "Tapping copies your review. On Google, pick the stars, paste it and tap Post.",
    thanksGoogle: "Thank you! Don't forget to tap Post on Google.",
    noGoogleLink: "Thank you! This shop hasn't added its Google link yet.",
    issuesTitle: "Sorry about that. What went wrong?",
    issues: { staff: "Staff", management: "Management", billing: "Billing", owner: "Owner", food: "Food / product", waiting: "Waiting time", cleanliness: "Cleanliness", price: "Price" },
    sendToOwner: "Send to the owner",
    sentTitle: (l) => `Thank you. The owner will see this (${l}).`,
    alsoGoogle: "You can also post a review on Google",
  },
  hi: {
    rateTitle: (n) => `${n} पर आपका अनुभव कैसा रहा?`,
    tapStar: "रेटिंग देने के लिए स्टार पर टैप करें",
    ratingLabels: ["खराब", "औसत से कम", "ठीक-ठाक", "अच्छा", "बहुत बढ़िया"],
    likedTitle: "आपको क्या अच्छा लगा?",
    likes: { staff: "अच्छा स्टाफ", service: "अच्छी सर्विस", quality: "अच्छी क्वालिटी", price: "सही दाम", speed: "जल्दी सर्विस", clean: "साफ़-सुथरी जगह" },
    extraLabel: "कुछ और? (वैकल्पिक)",
    showOptions: "रिव्यू के विकल्प देखें",
    loadingOptions: "विकल्प आ रहे हैं…",
    pickOne: "एक चुनें। आप इसे बदल सकते हैं।",
    writeOwn: "खुद लिखें",
    aiHelp: "मेरे लिखे से AI सुझाव लें",
    yourReview: "आपका रिव्यू",
    postOnGoogle: "कॉपी करें और Google पर पोस्ट करें",
    postHint: "टैप करते ही आपका रिव्यू कॉपी हो जाएगा। Google पर स्टार चुनें, पेस्ट करें और Post दबाएं।",
    thanksGoogle: "धन्यवाद! Google पर Post दबाना न भूलें।",
    noGoogleLink: "धन्यवाद! इस दुकान ने अभी Google लिंक नहीं जोड़ा है।",
    issuesTitle: "हमें खेद है। क्या गलत हुआ?",
    issues: { staff: "स्टाफ", management: "मैनेजमेंट", billing: "बिलिंग", owner: "मालिक", food: "खाना / सामान", waiting: "इंतज़ार", cleanliness: "सफ़ाई", price: "दाम" },
    sendToOwner: "मालिक को भेजें",
    sentTitle: (l) => `धन्यवाद। मालिक इसे देखेंगे (${l})।`,
    alsoGoogle: "आप Google पर भी रिव्यू दे सकते हैं",
  },
  bn: {
    rateTitle: (n) => `${n}-এ আপনার অভিজ্ঞতা কেমন ছিল?`,
    tapStar: "রেটিং দিতে তারায় ট্যাপ করুন",
    ratingLabels: ["খারাপ", "গড়ের নিচে", "মোটামুটি", "ভালো", "অসাধারণ"],
    likedTitle: "আপনার কী ভালো লেগেছে?",
    likes: { staff: "ভালো কর্মী", service: "ভালো পরিষেবা", quality: "ভালো মান", price: "ন্যায্য দাম", speed: "দ্রুত পরিষেবা", clean: "পরিষ্কার জায়গা" },
    extraLabel: "আর কিছু? (ঐচ্ছিক)",
    showOptions: "রিভিউর বিকল্প দেখুন",
    loadingOptions: "বিকল্প আসছে…",
    pickOne: "একটি বেছে নিন। বদলাতেও পারেন।",
    writeOwn: "নিজেই লিখব",
    aiHelp: "আমার লেখা থেকে AI পরামর্শ নিন",
    yourReview: "আপনার রিভিউ",
    postOnGoogle: "কপি করে Google-এ পোস্ট করুন",
    postHint: "ট্যাপ করলেই আপনার রিভিউ কপি হবে। Google-এ তারা বেছে নিন, পেস্ট করুন এবং Post চাপুন।",
    thanksGoogle: "ধন্যবাদ! Google-এ Post চাপতে ভুলবেন না।",
    noGoogleLink: "ধন্যবাদ! এই দোকান এখনো Google লিঙ্ক যোগ করেনি।",
    issuesTitle: "দুঃখিত। কী সমস্যা হয়েছিল?",
    issues: { staff: "কর্মী", management: "ম্যানেজমেন্ট", billing: "বিলিং", owner: "মালিক", food: "খাবার / পণ্য", waiting: "অপেক্ষা", cleanliness: "পরিচ্ছন্নতা", price: "দাম" },
    sendToOwner: "মালিককে পাঠান",
    sentTitle: (l) => `ধন্যবাদ। মালিক এটি দেখবেন (${l})।`,
    alsoGoogle: "আপনি Google-এও রিভিউ দিতে পারেন",
  },
};

/** 4-5 stars: suggestions + Google. 1-3 stars: ticked problems go to the owner. */
export const isHappy = (rating: number) => rating >= 4;

// English labels for the dashboard.
export const ISSUE_LABELS: Record<string, string> = { ...STRINGS.en.issues };
export const LIKE_LABELS: Record<string, string> = { ...STRINGS.en.likes };
