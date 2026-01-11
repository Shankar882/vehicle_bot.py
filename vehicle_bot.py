import requests
from bs4 import BeautifulSoup
import re
from flask import Flask, request, jsonify
from threading import Thread
from colorama import Fore, Style, init
import time
import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, filters, CallbackContext, CallbackQueryHandler

# Initialize colorama for colored output
init(autoreset=True)

# ===============================================
# CONFIGURATION
# ===============================================
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Linux; Android 6.0; Nexus 5 Build/MRA58N) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/138.0.0.0 Mobile Safari/537.36",
    "Referer": "https://vahanx.in/",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "gzip, deflate, br"
}

# Telegram Bot Configuration
TELEGRAM_TOKEN = "8246197225:AAF8UcsV2cE2nSc5Z4nA2MT39gHaClhb_e4"
ADMIN_CHAT_ID = 6823639645

# Enable logging
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# ===============================================
# ENHANCED VEHICLE INFO SCRAPER (SAME AS BEFORE)
# ===============================================
def get_comprehensive_vehicle_details(rc_number: str) -> dict:
    """Enhanced scraper combining both approaches for maximum detail extraction."""
    rc = rc_number.strip().upper()
    url = f"https://vahanx.in/rc-search/{rc}"
    
    try:
        response = requests.get(url, headers=HEADERS, timeout=10)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")
    except Exception as e:
        return {"error": f"Failed to fetch data: {str(e)}"}

    # Helper function to extract card values
    def extract_card(label):
        for div in soup.select(".hrcd-cardbody"):
            span = div.find("span")
            if span and label.lower() in span.text.lower():
                p = div.find("p")
                return p.get_text(strip=True) if p else None
        return None

    # Helper function to extract from sections
    def extract_from_section(header_text, keys):
        section = soup.find("h3", string=lambda s: s and header_text.lower() in s.lower())
        section_card = section.find_parent("div", class_="hrc-details-card") if section else None
        result = {}
        for key in keys:
            span = section_card.find("span", string=lambda s: s and key in s) if section_card else None
            if span:
                val = span.find_next("p")
                result[key.lower().replace(" ", "_")] = val.get_text(strip=True) if val else None
        return result

    # Generic value extractor
    def get_value(label):
        try:
            div = soup.find("span", string=label)
            if div:
                div = div.find_parent("div")
                p = div.find("p") if div else None
                return p.get_text(strip=True) if p else None
        except:
            return None

    # Extract registration number from h1
    try:
        registration_number = soup.find("h1").text.strip()
    except:
        registration_number = rc

    # Extract main card details
    modal_name = extract_card("Modal Name") or get_value("Model Name")
    owner_name = extract_card("Owner Name") or get_value("Owner Name")
    code = extract_card("Code")
    city = extract_card("City Name") or get_value("City Name")
    phone = extract_card("Phone") or get_value("Phone")
    website = extract_card("Website")
    address = extract_card("Address") or get_value("Address")

    # Extract ownership details
    ownership = extract_from_section("Ownership Details", [
        "Owner Name", "Father's Name", "Owner Serial No", "Registration Number", "Registered RTO"
    ])

    # Extract vehicle details
    vehicle = extract_from_section("Vehicle Details", [
        "Model Name", "Maker Model", "Vehicle Class", "Fuel Type", "Fuel Norms", 
        "Cubic Capacity", "Seating Capacity"
    ])

    # Extract insurance information
    insurance_expired_box = soup.select_one(".insurance-alert-box.expired .title")
    expired_days = None
    if insurance_expired_box:
        match = re.search(r"(\d+)", insurance_expired_box.text)
        expired_days = int(match.group(1)) if match else None
    
    insurance = extract_from_section("Insurance Information", [
        "Insurance Company", "Insurance No", "Insurance Expiry", "Insurance Upto"
    ])
    
    insurance_status = "Expired" if expired_days else "Active"
    
    # Extract important dates
    validity = extract_from_section("Important Dates", [
        "Registration Date", "Vehicle Age", "Fitness Upto", "Insurance Upto", 
        "Insurance Expiry In", "Tax Upto", "Tax Paid Upto"
    ])

    # Extract PUC details
    puc = extract_from_section("PUC Details", [
        "PUC No", "PUC Upto"
    ])

    # Extract other information
    other = extract_from_section("Other Information", [
        "Financer Name", "Financier Name", "Cubic Capacity", "Seating Capacity", 
        "Permit Type", "Blacklist Status", "NOC Details"
    ])

    # Compile comprehensive data
    data = {
        "registration_number": registration_number,
        "status": "success",
        "basic_info": {
            "model_name": modal_name,
            "owner_name": owner_name,
            "fathers_name": get_value("Father's Name") or ownership.get("father's_name"),
            "code": code,
            "city": city,
            "phone": phone,
            "website": website,
            "address": address
        },
        "ownership_details": {
            "owner_name": ownership.get("owner_name") or owner_name,
            "fathers_name": ownership.get("father's_name"),
            "serial_no": ownership.get("owner_serial_no") or get_value("Owner Serial No"),
            "rto": ownership.get("registered_rto") or get_value("Registered RTO")
        },
        "vehicle_details": {
            "maker": vehicle.get("model_name") or modal_name,
            "model": vehicle.get("maker_model") or get_value("Maker Model"),
            "vehicle_class": vehicle.get("vehicle_class") or get_value("Vehicle Class"),
            "fuel_type": vehicle.get("fuel_type") or get_value("Fuel Type"),
            "fuel_norms": vehicle.get("fuel_norms") or get_value("Fuel Norms"),
            "cubic_capacity": vehicle.get("cubic_capacity") or other.get("cubic_capacity"),
            "seating_capacity": vehicle.get("seating_capacity") or other.get("seating_capacity")
        },
        "insurance": {
            "status": insurance_status,
            "company": insurance.get("insurance_company") or get_value("Insurance Company"),
            "policy_number": insurance.get("insurance_no") or get_value("Insurance No"),
            "expiry_date": insurance.get("insurance_expiry") or get_value("Insurance Expiry"),
            "valid_upto": insurance.get("insurance_upto") or get_value("Insurance Upto"),
            "expired_days_ago": expired_days
        },
        "validity": {
            "registration_date": validity.get("registration_date") or get_value("Registration Date"),
            "vehicle_age": validity.get("vehicle_age") or get_value("Vehicle Age"),
            "fitness_upto": validity.get("fitness_upto") or get_value("Fitness Upto"),
            "insurance_upto": validity.get("insurance_upto") or get_value("Insurance Upto"),
            "insurance_status": validity.get("insurance_expiry_in"),
            "tax_upto": validity.get("tax_upto") or validity.get("tax_paid_upto") or get_value("Tax Upto")
        },
        "puc_details": {
            "puc_number": puc.get("puc_no") or get_value("PUC No"),
            "puc_valid_upto": puc.get("puc_upto") or get_value("PUC Upto")
        },
        "other_info": {
            "financer": other.get("financer_name") or other.get("financier_name") or get_value("Financier Name"),
            "permit_type": other.get("permit_type") or get_value("Permit Type"),
            "blacklist_status": other.get("blacklist_status") or get_value("Blacklist Status"),
            "noc": other.get("noc_details") or get_value("NOC Details")
        }
    }

    # Remove None values
    def clean_dict(d):
        if isinstance(d, dict):
            return {k: clean_dict(v) for k, v in d.items() if v is not None and v != ""}
        return d
    
    return clean_dict(data)

# ===============================================
# TELEGRAM BOT FUNCTIONS
# ===============================================
def format_vehicle_details_for_telegram(data):
    """Format vehicle details for Telegram message"""
    if data.get("error"):
        return f"❌ *Error:* {data['error']}"
    
    message = f"🚗 *Vehicle Details for {data['registration_number']}*\n\n"
    
    # Basic Information
    if data.get("basic_info"):
        bi = data["basic_info"]
        message += "📋 *BASIC INFORMATION*\n"
        message += "┅┅┅┅┅┅┅┅┅┅┅┅┅┅┅\n"
        if bi.get("owner_name"):
            message += f"• 👤 *Owner:* {bi['owner_name']}\n"
        if bi.get("fathers_name"):
            message += f"• 👨 *Father's Name:* {bi['fathers_name']}\n"
        if bi.get("model_name"):
            message += f"• 🚗 *Model:* {bi['model_name']}\n"
        if bi.get("city"):
            message += f"• 🏙️ *City:* {bi['city']}\n"
        if bi.get("phone"):
            message += f"• 📞 *Phone:* {bi['phone']}\n"
        message += "\n"
    
    # Vehicle Details
    if data.get("vehicle_details"):
        vd = data["vehicle_details"]
        message += "🚙 *VEHICLE SPECIFICATIONS*\n"
        message += "┅┅┅┅┅┅┅┅┅┅┅┅┅┅┅\n"
        if vd.get("vehicle_class"):
            message += f"• 🏷️ *Class:* {vd['vehicle_class']}\n"
        if vd.get("fuel_type"):
            message += f"• ⛽ *Fuel:* {vd['fuel_type']}\n"
        if vd.get("cubic_capacity"):
            message += f"• 🔧 *CC:* {vd['cubic_capacity']}\n"
        if vd.get("seating_capacity"):
            message += f"• 💺 *Seats:* {vd['seating_capacity']}\n"
        message += "\n"
    
    # Insurance Details
    if data.get("insurance"):
        ins = data["insurance"]
        message += "🛡️ *INSURANCE DETAILS*\n"
        message += "┅┅┅┅┅┅┅┅┅┅┅┅┅┅┅\n"
        status_icon = "❌" if ins.get("status") == "Expired" else "✅"
        message += f"• {status_icon} *Status:* {ins.get('status', 'Unknown')}\n"
        if ins.get("company"):
            message += f"• 🏢 *Company:* {ins['company']}\n"
        if ins.get("valid_upto"):
            message += f"• 📅 *Valid Upto:* {ins['valid_upto']}\n"
        if ins.get("expired_days_ago"):
            message += f"• ⚠️ *Expired:* {ins['expired_days_ago']} days ago\n"
        message += "\n"
    
    # Validity Information
    if data.get("validity"):
        val = data["validity"]
        message += "📅 *VALIDITY INFORMATION*\n"
        message += "┅┅┅┅┅┅┅┅┅┅┅┅┅┅┅\n"
        if val.get("registration_date"):
            message += f"• 📆 *Reg. Date:* {val['registration_date']}\n"
        if val.get("vehicle_age"):
            message += f"• ⏳ *Vehicle Age:* {val['vehicle_age']}\n"
        if val.get("fitness_upto"):
            message += f"• ✅ *Fitness Upto:* {val['fitness_upto']}\n"
        if val.get("tax_upto"):
            message += f"• 💵 *Tax Upto:* {val['tax_upto']}\n"
        message += "\n"
    
    # PUC Details
    if data.get("puc_details") and any(data["puc_details"].values()):
        puc = data["puc_details"]
        message += "🔍 *PUC DETAILS*\n"
        message += "┅┅┅┅┅┅┅┅┅┅┅┅┅┅┅\n"
        if puc.get("puc_valid_upto"):
            message += f"• 📅 *Valid Upto:* {puc['puc_valid_upto']}\n"
        message += "\n"
    
    # Add footer
    message += f"📊 *Data Source:* vahanx.in\n"
    message += f"⏰ *Time:* {time.strftime('%Y-%m-%d %H:%M:%S')}"
    
    return message

# ===============================================
# TELEGRAM BOT HANDLERS
# ===============================================
async def start(update: Update, context: CallbackContext) -> None:
    """Send a message when the command /start is issued."""
    user = update.effective_user
    welcome_message = (
        f"👋 Hello {user.first_name}!\n\n"
        "🚗 *Welcome to Vehicle Information Bot*\n\n"
        "I can fetch vehicle details using RC number.\n\n"
        "*Available Commands:*\n"
        "▫️ /start - Start the bot\n"
        "▫️ /help - Show help message\n"
        "▫️ /about - About this bot\n"
        "▫️ /stats - Bot statistics\n\n"
        "*How to use:*\n"
        "Just send me a vehicle RC number (e.g., DL01AB1234)\n\n"
        "⚠️ *Note:* Data is fetched from public sources for informational purposes only."
    )
    
    keyboard = [
        [InlineKeyboardButton("🚗 Search Vehicle", switch_inline_query_current_chat="")],
        [InlineKeyboardButton("📖 Help", callback_data='help'),
         InlineKeyboardButton("ℹ️ About", callback_data='about')]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await update.message.reply_text(
        welcome_message, 
        reply_markup=reply_markup,
        parse_mode='Markdown'
    )
    
    # Notify admin
    admin_msg = f"🆕 New user started the bot:\nID: {user.id}\nName: {user.full_name}\nUsername: @{user.username}"
    await context.bot.send_message(chat_id=ADMIN_CHAT_ID, text=admin_msg)

async def help_command(update: Update, context: CallbackContext) -> None:
    """Send a message when the command /help is issued."""
    help_text = (
        "📖 *Help Guide*\n\n"
        "*How to search vehicle details:*\n"
        "1. Send RC number directly (e.g., DL01AB1234)\n"
        "2. Format: XX##XX####\n"
        "   - First 2 chars: State code\n"
        "   - Next 2 digits: RTO code\n"
        "   - Next 2 chars: Series\n"
        "   - Last 4 digits: Number\n\n"
        "*Examples:*\n"
        "• DL01AB1234\n"
        "• MH02CD5678\n"
        "• KA03EF9012\n\n"
        "*Features:*\n"
        "• Owner details\n"
        "• Vehicle specifications\n"
        "• Insurance status\n"
        "• Fitness validity\n"
        "• PUC details\n"
        "• Tax information\n\n"
        "❓ *For issues:* Contact admin"
    )
    await update.message.reply_text(help_text, parse_mode='Markdown')

async def about_command(update: Update, context: CallbackContext) -> None:
    """Send a message when the command /about is issued."""
    about_text = (
        "ℹ️ *About This Bot*\n\n"
        "*Vehicle Information Bot*\n"
        "Version: 2.0\n\n"
        "*Description:*\n"
        "This bot fetches vehicle details from public databases using RC number.\n\n"
        "*Data Source:* vahanx.in\n"
        "*Technology:* Python, BeautifulSoup\n"
        "*Developer:* @VehicleInfoBot\n\n"
        "⚠️ *Disclaimer:*\n"
        "• Information is for reference only\n"
        "• Verify with official sources\n"
        "• Use responsibly\n\n"
        "👨‍💻 *Developer Contact:*\n"
        "For queries/suggestions"
    )
    await update.message.reply_text(about_text, parse_mode='Markdown')

async def stats_command(update: Update, context: CallbackContext) -> None:
    """Send bot statistics."""
    stats_text = (
        "📊 *Bot Statistics*\n\n"
        "*Status:* ✅ Online\n"
        "*Version:* 2.0\n"
        "*Users:* Growing daily\n"
        "*Uptime:* 24/7\n\n"
        "*Recent Updates:*\n"
        "• Enhanced data parsing\n"
        "• Faster response time\n"
        "• Better error handling\n\n"
        "🚀 *Coming Soon:*\n"
        "• Multiple vehicle search\n"
        "• History feature\n"
        "• PDF report generation"
    )
    await update.message.reply_text(stats_text, parse_mode='Markdown')

async def handle_rc_number(update: Update, context: CallbackContext) -> None:
    """Handle RC number input from user."""
    rc_number = update.message.text.strip().upper()
    
    # Validate RC number format (basic validation)
    if not re.match(r'^[A-Z]{2}\d{2}[A-Z]{1,2}\d{1,4}$', rc_number):
        await update.message.reply_text(
            "❌ *Invalid RC Number Format!*\n\n"
            "Please use format: *XX##XX####*\n"
            "*Example:* DL01AB1234\n\n"
            "Where:\n"
            "• First 2 letters: State (DL, MH, KA, etc.)\n"
            "• Next 2 digits: RTO code\n"
            "• Next 1-2 letters: Series\n"
            "• Last 1-4 digits: Number\n\n"
            "Try again with valid RC number.",
            parse_mode='Markdown'
        )
        return
    
    # Send searching message
    search_msg = await update.message.reply_text(
        f"🔍 *Searching for {rc_number}...*\n"
        "Please wait while I fetch vehicle details...",
        parse_mode='Markdown'
    )
    
    try:
        # Fetch vehicle details
        data = get_comprehensive_vehicle_details(rc_number)
        
        if data.get("error"):
            await search_msg.edit_text(
                f"❌ *Error Fetching Data*\n\n"
                f"*RC Number:* {rc_number}\n"
                f"*Error:* {data['error']}\n\n"
                "Possible reasons:\n"
                "• Invalid RC number\n"
                "• Network issue\n"
                "• Data not available\n\n"
                "Please check the RC number and try again.",
                parse_mode='Markdown'
            )
            return
        
        # Format and send results
        formatted_message = format_vehicle_details_for_telegram(data)
        
        # Create buttons for more actions
        keyboard = [
            [InlineKeyboardButton("🔄 Search Another", callback_data='new_search'),
             InlineKeyboardButton("📋 Full Details", callback_data=f'full_{rc_number}')],
            [InlineKeyboardButton("📤 Share", switch_inline_query=rc_number)]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await search_msg.edit_text(
            formatted_message,
            reply_markup=reply_markup,
            parse_mode='Markdown'
        )
        
        # Log successful search
        logger.info(f"Vehicle details fetched for {rc_number}")
        
    except Exception as e:
        logger.error(f"Error processing RC {rc_number}: {str(e)}")
        await search_msg.edit_text(
            f"❌ *Internal Error*\n\n"
            f"Sorry, there was an error processing your request.\n"
            f"Error: {str(e)[:100]}\n\n"
            "Please try again later.",
            parse_mode='Markdown'
        )

async def button_callback(update: Update, context: CallbackContext) -> None:
    """Handle button callbacks."""
    query = update.callback_query
    await query.answer()
    
    data = query.data
    
    if data == 'help':
        await help_command_with_query(query, context)
    elif data == 'about':
        await about_command_with_query(query, context)
    elif data == 'new_search':
        await new_search(query, context)
    elif data.startswith('full_'):
        rc_number = data[5:]
        await show_full_details(query, context, rc_number)

async def help_command_with_query(query, context):
    """Send help message for callback query."""
    help_text = (
        "📖 *Help Guide*\n\n"
        "Send any RC number to get vehicle details.\n"
        "Format: XX##XX#### (e.g., DL01AB1234)\n\n"
        "*Need help?* Contact admin."
    )
    await query.edit_message_text(help_text, parse_mode='Markdown')

async def about_command_with_query(query, context):
    """Send about message for callback query."""
    about_text = "ℹ️ *Vehicle Info Bot*\nFetch vehicle details using RC number.\n\nData source: vahanx.in"
    await query.edit_message_text(about_text, parse_mode='Markdown')

async def new_search(query, context):
    """Initiate new search."""
    await query.edit_message_text(
        "🔄 *New Search*\n\n"
        "Please send me a vehicle RC number.\n"
        "*Example:* DL01AB1234\n\n"
        "I'll fetch all available details for you.",
        parse_mode='Markdown'
    )

async def show_full_details(query, context, rc_number):
    """Show full details in a separate message."""
    try:
        data = get_comprehensive_vehicle_details(rc_number)
        
        if data.get("error"):
            await query.message.reply_text(f"Error: {data['error']}")
            return
        
        # Create detailed message
        detailed_msg = f"📋 *Complete Details for {rc_number}*\n\n"
        
        for category, details in data.items():
            if category not in ['registration_number', 'status'] and details:
                detailed_msg += f"*{category.upper().replace('_', ' ')}*\n"
                if isinstance(details, dict):
                    for key, value in details.items():
                        if value:
                            key_formatted = key.replace('_', ' ').title()
                            detailed_msg += f"• *{key_formatted}:* {value}\n"
                detailed_msg += "\n"
        
        await query.message.reply_text(
            detailed_msg[:4000],  # Telegram message limit
            parse_mode='Markdown'
        )
        
    except Exception as e:
        await query.message.reply_text(f"Error fetching full details: {str(e)}")

async def error_handler(update: Update, context: CallbackContext) -> None:
    """Log errors and send message to admin."""
    logger.error(f"Update {update} caused error {context.error}")
    
    # Notify admin about error
    error_msg = f"⚠️ *Bot Error*\n\n{str(context.error)[:500]}"
    await context.bot.send_message(
        chat_id=ADMIN_CHAT_ID, 
        text=error_msg,
        parse_mode='Markdown'
    )

# ===============================================
# MAIN FUNCTION
# ===============================================
def main() -> None:
    """Start the bot."""
    # Create the Application
    application = Application.builder().token(TELEGRAM_TOKEN).build()
    
    # Add command handlers
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("about", about_command))
    application.add_handler(CommandHandler("stats", stats_command))
    
    # Add message handler for RC numbers
    application.add_handler(MessageHandler(
        filters.TEXT & ~filters.COMMAND, 
        handle_rc_number
    ))
    
    # Add callback query handler
    application.add_handler(CallbackQueryHandler(button_callback))
    
    # Add error handler
    application.add_error_handler(error_handler)
    
    # Start the Bot
    print(f"{Fore.GREEN}🚀 Starting Telegram Bot...{Style.RESET_ALL}")
    print(f"{Fore.CYAN}🤖 Bot Username: @{application.bot.username}{Style.RESET_ALL}")
    print(f"{Fore.YELLOW}📊 Admin Chat ID: {ADMIN_CHAT_ID}{Style.RESET_ALL}")
    print(f"{Fore.GREEN}✅ Bot is now running! Press Ctrl+C to stop.{Style.RESET_ALL}")
    
    # Run the bot until you press Ctrl-C
    application.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == '__main__':
    main()
