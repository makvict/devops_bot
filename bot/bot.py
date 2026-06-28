import os
import re
import logging

import paramiko
import psycopg2
from dotenv import load_dotenv
from telegram import Update, ReplyKeyboardMarkup, ReplyKeyboardRemove
from telegram.ext import (
    Updater, CommandHandler, MessageHandler, Filters,
    ConversationHandler, CallbackContext,
)

load_dotenv()

TOKEN = os.getenv('TOKEN')
RM_HOST = os.getenv('RM_HOST')
RM_PORT = int(os.getenv('RM_PORT', 22))
RM_USER = os.getenv('RM_USER')
RM_PASSWORD = os.getenv('RM_PASSWORD')

DB_HOST = os.getenv('DB_HOST')
DB_PORT = int(os.getenv('DB_PORT', 5432))
DB_DATABASE = os.getenv('DB_DATABASE')
DB_USER = os.getenv('DB_USER')
DB_PASSWORD = os.getenv('DB_PASSWORD')

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
)
logger = logging.getLogger(__name__)


FIND_EMAIL, FIND_PHONE, VERIFY_PASSWORD, APT_LIST, \
    CONFIRM_EMAIL, CONFIRM_PHONE = range(6)


def run_remote(command):
    """Подключается по SSH к Master, выполняет команду и возвращает её вывод."""
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    try:
        client.connect(hostname=RM_HOST, username=RM_USER,
                       password=RM_PASSWORD, port=RM_PORT, timeout=10)
        stdin, stdout, stderr = client.exec_command(command)
        data = stdout.read().decode('utf-8', errors='ignore')
        err = stderr.read().decode('utf-8', errors='ignore')
        logger.info(f'SSH-команда выполнена: {command}')
        return data if data else err
    except Exception as e:
        logger.error(f'Ошибка SSH при команде "{command}": {e}')
        return f'Ошибка подключения к серверу: {e}'
    finally:
        client.close()


def db_connect():
    return psycopg2.connect(
        host=DB_HOST, port=DB_PORT, dbname=DB_DATABASE,
        user=DB_USER, password=DB_PASSWORD, connect_timeout=10,
    )


def db_fetch(query, params=None):
    conn = db_connect()
    try:
        with conn.cursor() as cur:
            cur.execute(query, params)
            return cur.fetchall()
    finally:
        conn.close()


def db_insert_many(query, rows):
    conn = db_connect()
    try:
        with conn.cursor() as cur:
            cur.executemany(query, rows)
        conn.commit()
        return True, len(rows)
    except Exception as e:
        conn.rollback()
        logger.error(f'Ошибка записи в БД: {e}')
        return False, str(e)
    finally:
        conn.close()


def send_long(update, text):
    """Telegram ограничивает сообщение 4096 символами."""
    if not text:
        text = 'Нет данных.'
    for i in range(0, len(text), 4000):
        update.message.reply_text(text[i:i + 4000])


YES_NO_KB = ReplyKeyboardMarkup(
    [['Да', 'Нет']], resize_keyboard=True, one_time_keyboard=True
)


def is_yes(text):
    return text.strip().lower() in ('да', 'yes', 'y', '+', 'ок', 'ok')


EMAIL_REGEX = re.compile(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}')

PHONE_REGEX = re.compile(
    r'(?:\+7|8)[\s\-]?\(?\d{3}\)?[\s\-]?\d{3}[\s\-]?\d{2}[\s\-]?\d{2}'
)

PASSWORD_REGEX = re.compile(
    r'^(?=.*[a-z])(?=.*[A-Z])(?=.*\d)(?=.*[!@#$%^&*()]).{8,}$'
)


def find_email_cmd(update: Update, context: CallbackContext):
    update.message.reply_text('Отправьте текст для поиска email-адресов:')
    return FIND_EMAIL


def find_email_step(update: Update, context: CallbackContext):
    emails = EMAIL_REGEX.findall(update.message.text)
    if not emails:
        update.message.reply_text('Email-адреса не найдены.')
        return ConversationHandler.END
    context.user_data['emails'] = emails
    result = '\n'.join(f'{i}. {e}' for i, e in enumerate(emails, 1))
    update.message.reply_text(result)
    update.message.reply_text('Записать найденные email в базу данных?',
                              reply_markup=YES_NO_KB)
    return CONFIRM_EMAIL


def confirm_email_step(update: Update, context: CallbackContext):
    emails = context.user_data.get('emails', [])
    if not is_yes(update.message.text):
        update.message.reply_text('Запись отменена.',
                                  reply_markup=ReplyKeyboardRemove())
        return ConversationHandler.END
    ok, info = db_insert_many(
        'INSERT INTO emails (email) VALUES (%s)', [(e,) for e in emails]
    )
    if ok:
        update.message.reply_text(f'Записано в БД: {info} шт.',
                                  reply_markup=ReplyKeyboardRemove())
    else:
        update.message.reply_text(f'Ошибка при записи в БД: {info}',
                                  reply_markup=ReplyKeyboardRemove())
    return ConversationHandler.END


def find_phone_cmd(update: Update, context: CallbackContext):
    update.message.reply_text('Отправьте текст для поиска номеров телефонов:')
    return FIND_PHONE


def find_phone_step(update: Update, context: CallbackContext):
    phones = PHONE_REGEX.findall(update.message.text)
    if not phones:
        update.message.reply_text('Номера телефонов не найдены.')
        return ConversationHandler.END
    context.user_data['phones'] = phones
    result = '\n'.join(f'{i}. {p}' for i, p in enumerate(phones, 1))
    update.message.reply_text(result)
    update.message.reply_text('Записать найденные номера в базу данных?',
                              reply_markup=YES_NO_KB)
    return CONFIRM_PHONE


def confirm_phone_step(update: Update, context: CallbackContext):
    phones = context.user_data.get('phones', [])
    if not is_yes(update.message.text):
        update.message.reply_text('Запись отменена.',
                                  reply_markup=ReplyKeyboardRemove())
        return ConversationHandler.END
    ok, info = db_insert_many(
        'INSERT INTO phone_numbers (phone_number) VALUES (%s)',
        [(p,) for p in phones]
    )
    if ok:
        update.message.reply_text(f'Записано в БД: {info} шт.',
                                  reply_markup=ReplyKeyboardRemove())
    else:
        update.message.reply_text(f'Ошибка при записи в БД: {info}',
                                  reply_markup=ReplyKeyboardRemove())
    return ConversationHandler.END


def verify_password_cmd(update: Update, context: CallbackContext):
    update.message.reply_text('Отправьте пароль для проверки:')
    return VERIFY_PASSWORD


def verify_password_step(update: Update, context: CallbackContext):
    if PASSWORD_REGEX.match(update.message.text):
        update.message.reply_text('Пароль сложный')
    else:
        update.message.reply_text('Пароль простой')
    return ConversationHandler.END


def get_emails(update, context):
    try:
        rows = db_fetch('SELECT id, email FROM emails ORDER BY id')
        if not rows:
            update.message.reply_text('Таблица email пуста.')
            return
        send_long(update, '\n'.join(f'{r[0]}. {r[1]}' for r in rows))
    except Exception as e:
        update.message.reply_text(f'Ошибка БД: {e}')


def get_phone_numbers(update, context):
    try:
        rows = db_fetch('SELECT id, phone_number FROM phone_numbers ORDER BY id')
        if not rows:
            update.message.reply_text('Таблица телефонов пуста.')
            return
        send_long(update, '\n'.join(f'{r[0]}. {r[1]}' for r in rows))
    except Exception as e:
        update.message.reply_text(f'Ошибка БД: {e}')


def get_repl_logs(update, context):
    lines = []
    try:
        rec = db_fetch('SELECT pg_is_in_recovery()')
        in_recovery = rec[0][0] if rec else None
        lines.append('=== Роль сервера ===')
        lines.append('standby (реплика)' if in_recovery else 'primary (master)')

        repl = db_fetch(
            "SELECT client_addr, state, sync_state, "
            "       sent_lsn, replay_lsn "
            "FROM pg_stat_replication"
        )
        lines.append('')
        lines.append('=== pg_stat_replication (подключённые реплики) ===')
        if repl:
            for r in repl:
                lines.append(
                    f'client={r[0]} state={r[1]} sync={r[2]} '
                    f'sent={r[3]} replay={r[4]}'
                )
        else:
            lines.append('Нет активных реплик (или это сама реплика).')

        slots = db_fetch(
            "SELECT slot_name, slot_type, active "
            "FROM pg_replication_slots"
        )
        lines.append('')
        lines.append('=== Слоты репликации ===')
        if slots:
            for s in slots:
                lines.append(f'{s[0]} type={s[1]} active={s[2]}')
        else:
            lines.append('Слотов нет.')

        wal = db_fetch('SELECT pg_current_wal_lsn()')
        if wal:
            lines.append('')
            lines.append(f'Текущая позиция WAL: {wal[0][0]}')

    except Exception as e:
        lines.append(f'Ошибка при запросе состояния репликации: {e}')

    send_long(update, '\n'.join(lines))


def get_release(update, context):
    send_long(update, run_remote('cat /etc/*release'))


def get_uname(update, context):
    send_long(update, run_remote('uname -m && uname -n && uname -r'))


def get_uptime(update, context):
    send_long(update, run_remote('uptime'))


def get_df(update, context):
    send_long(update, run_remote('df -h'))


def get_free(update, context):
    send_long(update, run_remote('free -h'))


def get_mpstat(update, context):
    send_long(update, run_remote('mpstat'))


def get_w(update, context):
    send_long(update, run_remote('w'))


def get_auths(update, context):
    send_long(update, run_remote('last -n 10'))


def get_critical(update, context):
    send_long(update, run_remote('journalctl -p crit -n 5 --no-pager'))


def get_ps(update, context):
    send_long(update, run_remote('ps aux | head -n 20'))


def get_ss(update, context):
    send_long(update, run_remote('ss -tuln'))


def get_services(update, context):
    send_long(update,
              run_remote('systemctl list-units --type=service --state=running --no-pager'))


def get_apt_list_cmd(update: Update, context: CallbackContext):
    update.message.reply_text(
        'Введите "all" для вывода всех пакетов или название пакета для поиска:'
    )
    return APT_LIST


def get_apt_list_step(update: Update, context: CallbackContext):
    query = update.message.text.strip()
    if query.lower() == 'all':
        send_long(update, run_remote('apt list --installed 2>/dev/null | head -n 50'))
    else:
        safe = re.sub(r'[^a-zA-Z0-9_\-+.]', '', query)
        send_long(update, run_remote(f'apt list --installed 2>/dev/null | grep {safe}'))
    return ConversationHandler.END


def start(update, context):
    text = (
        'Бот мониторинга, обработки текста и работы с БД.\n\n'
        'Текст:\n'
        '/find_email — поиск email + запись в БД\n'
        '/find_phone_number — поиск телефонов + запись в БД\n'
        '/verify_password — проверка пароля\n\n'
        'База данных:\n'
        '/get_emails — вывести email из таблицы\n'
        '/get_phone_numbers — вывести телефоны из таблицы\n'
        '/get_repl_logs — логи репликации\n\n'
        'Система:\n'
        '/get_release, /get_uname, /get_uptime\n'
        '/get_df, /get_free, /get_mpstat, /get_w\n'
        '/get_auths, /get_critical\n'
        '/get_ps, /get_ss, /get_apt_list, /get_services'
    )
    update.message.reply_text(text)


def cancel(update, context):
    update.message.reply_text('Действие отменено.',
                              reply_markup=ReplyKeyboardRemove())
    return ConversationHandler.END


def main():
    updater = Updater(TOKEN, use_context=True)
    dp = updater.dispatcher

    conv = ConversationHandler(
        entry_points=[
            CommandHandler('find_email', find_email_cmd),
            CommandHandler('find_phone_number', find_phone_cmd),
            CommandHandler('verify_password', verify_password_cmd),
            CommandHandler('get_apt_list', get_apt_list_cmd),
        ],
        states={
            FIND_EMAIL:      [MessageHandler(Filters.text & ~Filters.command, find_email_step)],
            CONFIRM_EMAIL:   [MessageHandler(Filters.text & ~Filters.command, confirm_email_step)],
            FIND_PHONE:      [MessageHandler(Filters.text & ~Filters.command, find_phone_step)],
            CONFIRM_PHONE:   [MessageHandler(Filters.text & ~Filters.command, confirm_phone_step)],
            VERIFY_PASSWORD: [MessageHandler(Filters.text & ~Filters.command, verify_password_step)],
            APT_LIST:        [MessageHandler(Filters.text & ~Filters.command, get_apt_list_step)],
        },
        fallbacks=[CommandHandler('cancel', cancel)],
    )
    dp.add_handler(conv)

    dp.add_handler(CommandHandler(['start', 'help'], start))
    dp.add_handler(CommandHandler('get_emails', get_emails))
    dp.add_handler(CommandHandler('get_phone_numbers', get_phone_numbers))
    dp.add_handler(CommandHandler('get_repl_logs', get_repl_logs))
    dp.add_handler(CommandHandler('get_release', get_release))
    dp.add_handler(CommandHandler('get_uname', get_uname))
    dp.add_handler(CommandHandler('get_uptime', get_uptime))
    dp.add_handler(CommandHandler('get_df', get_df))
    dp.add_handler(CommandHandler('get_free', get_free))
    dp.add_handler(CommandHandler('get_mpstat', get_mpstat))
    dp.add_handler(CommandHandler('get_w', get_w))
    dp.add_handler(CommandHandler('get_auths', get_auths))
    dp.add_handler(CommandHandler('get_critical', get_critical))
    dp.add_handler(CommandHandler('get_ps', get_ps))
    dp.add_handler(CommandHandler('get_ss', get_ss))
    dp.add_handler(CommandHandler('get_services', get_services))

    logger.info('Бот запущен')
    updater.start_polling()
    updater.idle()


if __name__ == '__main__':
    main()
