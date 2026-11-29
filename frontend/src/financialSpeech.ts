const hi=['शून्य','एक','दो','तीन','चार','पाँच','छह','सात','आठ','नौ','दस','ग्यारह','बारह','तेरह','चौदह','पंद्रह','सोलह','सत्रह','अठारह','उन्नीस','बीस','इक्कीस','बाईस','तेईस','चौबीस','पच्चीस','छब्बीस','सत्ताईस','अट्ठाईस','उनतीस','तीस','इकतीस','बत्तीस','तैंतीस','चौंतीस','पैंतीस','छत्तीस','सैंतीस','अड़तीस','उनतालीस','चालीस','इकतालीस','बयालीस','तैंतालीस','चवालीस','पैंतालीस','छियालीस','सैंतालीस','अड़तालीस','उनचास','पचास','इक्यावन','बावन','तिरपन','चौवन','पचपन','छप्पन','सत्तावन','अट्ठावन','उनसठ','साठ','इकसठ','बासठ','तिरेसठ','चौंसठ','पैंसठ','छियासठ','सड़सठ','अड़सठ','उनहत्तर','सत्तर','इकहत्तर','बहत्तर','तिहत्तर','चौहत्तर','पचहत्तर','छिहत्तर','सतहत्तर','अठहत्तर','उनासी','अस्सी','इक्यासी','बयासी','तिरासी','चौरासी','पचासी','छियासी','सत्तासी','अट्ठासी','नवासी','नब्बे','इक्यानवे','बानवे','तिरानवे','चौरानवे','पचानवे','छियानवे','सत्तानवे','अट्ठानवे','निन्यानवे'];
function hiInt(n:number):string{if(n<100)return hi[n];if(n<1000){const h=Math.floor(n/100);const r=n%100;return `${hi[h]} सौ${r?' '+hiInt(r):''}`;}for(const [scale,name] of [[10000000,'करोड़'],[100000,'लाख'],[1000,'हज़ार']] as const){if(n>=scale){const q=Math.floor(n/scale),r=n%scale;return `${hiInt(q)} ${name}${r?' '+hiInt(r):''}`;}}return String(n);}
function enInt(n:number):string{if(n<20)return ['zero','one','two','three','four','five','six','seven','eight','nine','ten','eleven','twelve','thirteen','fourteen','fifteen','sixteen','seventeen','eighteen','nineteen'][n];if(n<100){const tens=['','','twenty','thirty','forty','fifty','sixty','seventy','eighty','ninety'][Math.floor(n/10)];return tens+(n%10?` ${enInt(n%10)}`:'');}if(n<1000)return `${enInt(Math.floor(n/100))} hundred${n%100?` ${enInt(n%100)}`:''}`;for(const [scale,name] of [[10000000,'crore'],[100000,'lakh'],[1000,'thousand']] as const){if(n>=scale)return `${enInt(Math.floor(n/scale))} ${name}${n%scale?` ${enInt(n%scale)}`:''}`;}return String(n);}
export function formatFinancialSpeech(text:string,language:'hi'|'en'){
 const hindi=language==='hi';
 const integer=hindi?hiInt:enInt;
 const rupees=hindi?' रुपये':' rupees';
 const percent=hindi?' प्रतिशत':' percent';
 const amount='(?<![\\d.,+\\-−])[+\\-−]?(?:\\d{1,3}(?:,\\d{2})*,\\d{3}|\\d{1,3}(?:,\\d{3})+|\\d+)(?:\\.\\d+)?(?!\\d|[.,]\\d)';
 const currency='(?:₹|(?<![\\p{L}\\p{M}])(?:INR|rupees?|rupaye|रुपये)(?![\\p{L}\\p{M}]))';
 const number=(raw:string)=>{
  const sign=raw.startsWith('-')||raw.startsWith('−')?(hindi?'ऋण ':'minus '):raw.startsWith('+')?(hindi?'धन ':'plus '):'';
  const [whole,decimal]=raw.replace(/,/g,'').replace(/^[+\-−]/,'').split('.');
  const value=Number(whole);
  const spokenWhole=Number.isSafeInteger(value)?integer(value):[...whole].map(digit=>integer(Number(digit))).join(' ');
  const spokenDecimal=decimal?` ${hindi?'दशमलव':'point'} ${[...decimal].map(digit=>integer(Number(digit))).join(' ')}`:'';
  return sign+spokenWhole+spokenDecimal;
 };
 return text.replace(new RegExp(`${currency}\\s*(${amount})|(${amount})\\s*${currency}`,'giu'),(_match,prefix,suffix)=>number(prefix||suffix)+rupees)
  .replace(new RegExp(`(${amount})\\s*(?:%|percent(?:age)?\\b)`,'giu'),(_match,value)=>number(value)+percent);
}
