// WebSocket connection
const USER_ID = $('#logged-in-user').val();

// Initialize WebSocket
let loc = window.location;
let wsStart = 'ws://';

if (loc.protocol === 'https:') {
    wsStart = 'wss://';
}

let endpoint = wsStart + loc.host + loc.pathname;
var socket = new WebSocket(endpoint);

socket.onopen = function(e) {
    console.log('WebSocket connection established', e);
};

socket.onmessage = function(e) {
    console.log('Message received', e);
    let data = JSON.parse(e.data);
    let message = data.message;
    let sent_by_id = data.sent_by;
    let thread_id = data.thread_id;
    let sender_profile_img_url = data.sender_profile_img_url;
    
    displayNewMessage(message, sent_by_id, thread_id, sender_profile_img_url);
};

socket.onerror = function(e) {
    console.log('WebSocket error', e);
};

socket.onclose = function(e) {
    console.log('WebSocket closed', e);
    // Implement reconnection logic here if needed
};

 
//  
$(document).on('submit', '.message-form', function(e) {
    e.preventDefault();
    
    const form = $(this);
    const messageInput = form.find('.message-input');
    const message = messageInput.val().trim();
    
    if (!message) return;
    
    const thread_id = form.data('thread-id');
    const chatWindow = form.closest('.chat-window');
    const send_to = chatWindow.data('other-user');
    
    const data = {
        'message': message,
        'sent_by': USER_ID,
        'send_to': send_to,
        'thread_id': thread_id
    };
    
    socket.send(JSON.stringify(data));
    messageInput.val('');
    
     
});

 
function displayNewMessage(message, sent_by_id, thread_id, profile_img_url) {
    if (!message.trim()) return;
    
    const chat_id = 'chat_' + thread_id;
    const messagesContainer = $(`.chat-window[chat-id="${chat_id}"] .messages-container`);
    
    // Check if this message is already displayed (compare last message)
    const lastMessage = messagesContainer.find('.message').last();
    if (lastMessage.length && lastMessage.find('.message-content p').text() === message) {
        return; // Skip if this message is already displayed
    }
    
    const isCurrentUser = sent_by_id == USER_ID;
    let messageElement;
    
    if (isCurrentUser) {
        messageElement = `
            <div class="message sent">
                <div class="message-avatar">
                    <img src="${profile_img_url}" class="avatar-img">
                </div>            
                <div class="message-content">
                    <p>${message}</p>
                    <span class="message-time">${new Date().toLocaleTimeString([], {hour: '2-digit', minute:'2-digit'})}</span>
                </div>
            </div>
        `;
    } else {
        messageElement = `
            <div class="message received">
                <div class="message-avatar">
                    <img src="${profile_img_url}" class="avatar-img">
                </div>
                <div class="message-content">
                    <p>${message}</p>
                    <span class="message-time">${new Date().toLocaleTimeString([], {hour: '2-digit', minute:'2-digit'})}</span>
                </div>
            </div>
        `;
    }
    
    messagesContainer.append(messageElement);
    scrollToBottom(chat_id);
    updateConversationPreview(thread_id, message);
}

function scrollToBottom(chat_id) {
    const messagesContainer = $(`.chat-window[chat-id="${chat_id}"] .messages-container`);
    messagesContainer.scrollTop(messagesContainer[0].scrollHeight);
}

function updateConversationPreview(thread_id, message) {
    const conversationItem = $(`.conversation-item[data-thread-id="${thread_id}"]`);
    
    if (conversationItem.length) {
        conversationItem.find('.conversation-preview').text(message);
        conversationItem.find('.conversation-time').text(new Date().toLocaleTimeString([], {hour: '2-digit', minute:'2-digit'}));
        
        // Move to top of conversation list
        conversationItem.parent().prepend(conversationItem);
    }
}

// Initialize chat functionality
$(document).ready(function() {
    // Scroll to bottom of active chat on load
    const activeChat = $('.chat-window.active');
    if (activeChat.length) {
        scrollToBottom(activeChat.attr('chat-id'));
    }
});