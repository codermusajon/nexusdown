from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from . import media, share, texts


def _rows(buttons, per_row):
    return [buttons[i:i + per_row] for i in range(0, len(buttons), per_row)]


def option_label(opt, limit_mb):
    size = media.human_size(opt['size'])
    if opt['kind'] == 'file':
        return f"📄 {opt['label']}" + (f" · {size}" if size else '')
    if opt['locked']:
        return f"🔒 {opt['height']}p (Premium)"
    icon = ('🔗' if share.enabled() else '🚫') if opt['too_big'] else ('🖼' if opt['kind'] == 'photo' else '📹')
    name = f"{opt['height']}p" if opt['kind'] == 'video' and opt['height'] else opt['label']
    return f"{icon} {name}" + (f" · {size}" if size else '')


def formats(token, options, limit_mb, with_audio=True):
    buttons = [
        InlineKeyboardButton(text=option_label(opt, limit_mb), callback_data=f"v:{token}:{i}")
        for i, opt in enumerate(options) if opt['kind'] in ('video', 'photo')
    ]
    rows = _rows(buttons, 2)
    if with_audio:
        rows.append([InlineKeyboardButton(text=texts.BTN_AUDIO, callback_data=f"a:{token}"),
                     InlineKeyboardButton(text=texts.BTN_SHAZAM, callback_data=f"z:{token}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def files(token, options, limit_mb):
    rows = [[InlineKeyboardButton(text=option_label(opt, limit_mb), callback_data=f"f:{token}:{i}")]
            for i, opt in enumerate(options) if opt['kind'] == 'file']
    return InlineKeyboardMarkup(inline_keyboard=rows)


def after_video(token, link_url=None, link_data=None):
    """MP3 + Shazam, and the browser link: a URL button, or a button that makes the link on demand."""
    rows = [[InlineKeyboardButton(text=texts.BTN_AUDIO, callback_data=f"a:{token}"),
             InlineKeyboardButton(text=texts.BTN_SHAZAM, callback_data=f"z:{token}")]]
    if link_url:
        rows.append([InlineKeyboardButton(text=texts.BTN_LINK, url=link_url)])
    elif link_data:
        rows.append([InlineKeyboardButton(text=texts.BTN_LINK, callback_data=link_data)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def link_button(url):
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=texts.BTN_LINK, url=url)]])


def track(token, track_info):
    rows = [[InlineKeyboardButton(text=texts.BTN_DOWNLOAD_MP3, callback_data=f"m:{token}")]]
    links = []
    if track_info.get('shazam_url'):
        links.append(InlineKeyboardButton(text='Shazam', url=track_info['shazam_url']))
    if track_info.get('apple_url'):
        links.append(InlineKeyboardButton(text='Apple Music', url=track_info['apple_url']))
    if links:
        rows.append(links)
    return InlineKeyboardMarkup(inline_keyboard=rows)


def search_results(token, count):
    buttons = [InlineKeyboardButton(text=str(i + 1), callback_data=f"y:{token}:{i}") for i in range(count)]
    return InlineKeyboardMarkup(inline_keyboard=_rows(buttons, 4))


def pdf_actions():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=texts.BTN_PDF_A4, callback_data='pdf:a4')],
        [InlineKeyboardButton(text=texts.BTN_PDF_FIT, callback_data='pdf:fit'),
         InlineKeyboardButton(text=texts.BTN_PDF_CLEAR, callback_data='pdf:clear')],
    ])


def app_code(refresh=False):
    button = InlineKeyboardButton(
        text=texts.BTN_REFRESH_CODE if refresh else texts.BTN_APP_CODE,
        callback_data='app:refresh' if refresh else 'app:code',
    )
    return InlineKeyboardMarkup(inline_keyboard=[[button]])
