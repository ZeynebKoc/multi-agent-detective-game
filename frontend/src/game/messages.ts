import type { ErrorCode } from '../api/errors'

const ERROR_MESSAGES: Record<ErrorCode, string> = {
  session_not_found: 'Bu oyun artık bulunamıyor. Lütfen yeni bir oyun başlatın.',
  character_not_found: 'Bu kişi vakada yer almıyor.',
  scenario_not_found: 'İstenen vaka bulunamadı.',
  not_started: 'Soruşturma henüz başlamadı. Sorgulamaya geçmek için soruşturmayı başlatın.',
  game_over: 'Oyun sona erdi. Yeni bir oyun başlatabilirsiniz.',
  time_up:
    'Süreniz doldu. Artık soru soramaz ve ipucu alamazsınız, ancak suçlamanızı yapabilirsiniz.',
  no_hints_left: 'Tüm ipuçlarını kullandınız.',
  llm_error: 'Şu anda yanıt alınamadı. İşleminiz kaydedilmedi; biraz sonra yeniden deneyin.',
  validation:
    'Yazdığınız metin gönderilemedi. Boş olmadığından ve uzunluk sınırını aşmadığından emin olun.',
  network: 'Oyuna bağlanılamadı. Lütfen biraz sonra yeniden deneyin.',
  timeout: 'Yanıt çok uzun sürdü. Lütfen yeniden deneyin.',
  unknown: 'Beklenmeyen bir sorun oluştu. Lütfen yeniden deneyin.',
}

export const errorMessage = (code: ErrorCode) => ERROR_MESSAGES[code]
