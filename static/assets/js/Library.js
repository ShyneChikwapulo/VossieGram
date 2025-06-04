$(document).ready(function() {
    // Configuration
    const outputList = $("#list-output");
    const bookUrl = "https://www.googleapis.com/books/v1/volumes?q=";
    const placeHldr = 'https://via.placeholder.com/150x200?text=No+Cover';
    const maxResults = 12; // Limit number of results
    
    // Initialize
    initSearch();
    setupEventListeners();
    
    function initSearch() {
        // Perform initial search with default term
        performSearch("python");
    }
    
    function setupEventListeners() {
        // Search button click handler
        $("#search").click(function() {
            const searchData = $("#search-box").val().trim();
            if (!searchData) {
                showError("Please enter a search term");
                return;
            }
            performSearch(searchData);
        });
        
        // Handle Enter key in search box
        $("#search-box").keypress(function(e) {
            if (e.which === 13) {
                $("#search").click();
            }
        });
        
        // Card click handler (event delegation)
        $(document).on("click", ".book-card", function() {
            const cardData = {
                bookImg: $(this).data("img"),
                title: $(this).data("title"),
                author: $(this).data("author"),
                publisher: $(this).data("publisher"),
                bookLink: $(this).data("link"),
                bookIsbn: $(this).data("isbn"),
                description: $(this).data("description")
            };
            showBookDetails(cardData);
        });
        
        // Close overlay handler
        $(document).on("click", ".close-overlay", function() {
            $(".book-overlay").remove();
        });
    }
    
    function performSearch(searchTerm) {
        showLoading();
        
        $.ajax({
            url: `${bookUrl}${encodeURIComponent(searchTerm)}&maxResults=${maxResults}`,
            dataType: "json",
            success: function(res) {
                if (!res.items || res.items.length === 0) {
                    showNoResults();
                    return;
                }
                displayResults(res.items);
            },
            error: function(xhr, status, error) {
                console.error("API Error:", error);
                showError("Failed to fetch books. Please try again later.");
            }
        });
    }
    
    function displayResults(books) {
        outputList.empty();
        
        books.forEach(book => {
            const volumeInfo = book.volumeInfo;
            const industryIdentifiers = volumeInfo.industryIdentifiers || [];
            
            const bookData = {
                img: volumeInfo.imageLinks?.thumbnail || placeHldr,
                title: volumeInfo.title || "Untitled",
                author: volumeInfo.authors ? volumeInfo.authors.join(", ") : "Unknown Author",
                publisher: volumeInfo.publisher || "Unknown Publisher",
                link: volumeInfo.previewLink || "#",
                isbn: industryIdentifiers.find(id => id.type === "ISBN_13")?.identifier || 
                      industryIdentifiers.find(id => id.type === "ISBN_10")?.identifier || 
                      "N/A",
                description: volumeInfo.description || "No description available."
            };
            
            outputList.append(createBookCard(bookData));
        });
        
        $(".book-list").addClass("visible");
    }
    
    function createBookCard(book) {
        const viewUrl = `book.html?isbn=${book.isbn}`;
        
        return `
        <div class="book-card" 
             data-img="${book.img}" 
             data-title="${book.title}" 
             data-author="${book.author}" 
             data-publisher="${book.publisher}" 
             data-link="${book.link}" 
             data-isbn="${book.isbn}" 
             data-description="${book.description}">
            <img src="${book.img}" alt="${book.title}" class="book-cover">
            <div class="book-info">
                <h3 class="book-title">${book.title}</h3>
                <p class="book-author">${book.author}</p>
                <a href="${viewUrl}" class="view-button">Read Book</a>
            </div>
        </div>`;
    }
    
    function showBookDetails(book) {
        const overlayHtml = `
        <div class="book-overlay active">
            <div class="overlay-inner">
                <button class="close-overlay"><i class="fas fa-times"></i></button>
                <div class="book-detail">
                    <div class="book-cover-container">
                        <img src="${book.bookImg}" alt="${book.title}" class="book-cover-large">
                    </div>
                    <div class="book-info">
                        <h3 class="book-title">${book.title}</h3>
                        <h4 class="book-author">${book.author}</h4>
                        <p class="book-publisher">${book.publisher}</p>
                        <p class="book-isbn">ISBN: ${book.bookIsbn}</p>
                        <div class="book-actions" >
                            <a href="book.html?isbn=${book.bookIsbn}" class="action-button" style="margin-right:10px;">
                                <i class="fas fa-book-open"></i> Read Book
                            </a>
                            <a href="${book.bookLink}" target="_blank" class="action-button secondary">
                                <i class="fas fa-external-link-alt"></i> More Info
                            </a>
                        </div>
                    </div>
                </div>
                <div class="book-description">
                    <h4>Description</h4>
                    <p>${book.description}</p>
                </div>
            </div>
        </div>`;
        
        $("body").append(overlayHtml);
    }
    
    function showLoading() {
        outputList.html(`
        <div class="loading-state">
            <i class="fas fa-spinner fa-spin"></i>
            <p>Searching for books...</p>
        </div>`);
    }
    
    function showNoResults() {
        outputList.html(`
        <div class="no-results">
            <i class="fas fa-book-open"></i>
            <p>No books found. Try a different search term.</p>
        </div>`);
    }
    
    function showError(message) {
        outputList.html(`
        <div class="error-state">
            <i class="fas fa-exclamation-triangle"></i>
            <p>${message}</p>
        </div>`);
    }
});