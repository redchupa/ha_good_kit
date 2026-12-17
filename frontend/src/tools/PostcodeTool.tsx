import { ExternalLink } from 'lucide-react';
import { useText } from '../hooks/language';

// The panel runs on Home Assistant's own origin, so it never loads third-party
// scripts. The postcode search opens on the provider's site in a new tab instead.
const SITES = [
  {
    href: 'https://www.juso.go.kr/',
    ko: '도로명주소 안내시스템 (juso.go.kr)',
    en: 'Road Name Address system (juso.go.kr)',
    descKo: '행정안전부 공식 주소 검색. 도로명·지번·영문 주소와 우편번호를 함께 보여 줍니다.',
    descEn: 'Official government address search with street, lot-based and English addresses plus the postcode.',
  },
  {
    href: 'https://www.epost.go.kr/search.RetrieveIntegrationNewZipCdList.comm',
    ko: '우체국 우편번호 검색 (epost.go.kr)',
    en: 'Korea Post postcode search (epost.go.kr)',
    descKo: '우정사업본부의 5자리 우편번호 검색.',
    descEn: 'Korea Post lookup for 5-digit postcodes.',
  },
];

export default function PostcodeTool() {
  const ui = useText();
  return (
    <div className="space-y-4">
      <p className="text-sm text-slate-500 dark:text-slate-400">
        {ui(
          '우편번호 검색은 외부 사이트에서 새 탭으로 열립니다. 이 패널은 외부 스크립트를 불러오지 않습니다.',
          'The postcode search opens on an external site in a new tab. This panel does not load any external script.',
        )}
      </p>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        {SITES.map((site) => (
          <a
            key={site.href}
            href={site.href}
            target="_blank"
            rel="noopener noreferrer"
            className="block p-4 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 hover:border-indigo-500 transition-colors"
          >
            <div className="flex items-center gap-2 font-semibold text-indigo-600 dark:text-indigo-300">
              {ui(site.ko, site.en)} <ExternalLink className="w-4 h-4 shrink-0" />
            </div>
            <div className="mt-1 text-xs text-slate-500 dark:text-slate-400">{ui(site.descKo, site.descEn)}</div>
          </a>
        ))}
      </div>
    </div>
  );
}
