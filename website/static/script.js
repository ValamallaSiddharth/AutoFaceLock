const header = document.querySelector(".site-header");
const menuButton = document.querySelector(".menu-toggle");
const navigation = document.querySelector(".site-nav");
const navLinks = document.querySelectorAll(".site-nav a");

function closeMenu() {
  menuButton.classList.remove("active");
  navigation.classList.remove("open");
  document.body.classList.remove("menu-open");
  menuButton.setAttribute("aria-expanded", "false");
  menuButton.setAttribute("aria-label", "Open navigation");
}

menuButton.addEventListener("click", () => {
  const isOpen = navigation.classList.toggle("open");
  menuButton.classList.toggle("active", isOpen);
  document.body.classList.toggle("menu-open", isOpen);
  menuButton.setAttribute("aria-expanded", String(isOpen));
  menuButton.setAttribute("aria-label", isOpen ? "Close navigation" : "Open navigation");
});
navLinks.forEach((link) => link.addEventListener("click", closeMenu));
window.addEventListener("scroll", () => header.classList.toggle("scrolled", window.scrollY > 20));

const fileInput = document.querySelector("#file-input");
const folderInput = document.querySelector("#folder-input");
const summary = document.querySelector(".selection-summary");
const summaryTitle = summary.querySelector("strong");
const summaryText = summary.querySelector("small");
const dropZone = document.querySelector(".drop-zone");
let droppedUploadItems = [];

function selectedInputItems() {
  const normalFiles = [...fileInput.files].map((file) => ({ file, path: file.name }));
  const folderFiles = [...folderInput.files].map((file) => ({
    file,
    path: file.webkitRelativePath || file.name
  }));
  return [...normalFiles, ...folderFiles, ...droppedUploadItems];
}

function updateSelection() {
  const items = selectedInputItems();
  summary.hidden = items.length === 0;
  summaryTitle.textContent = items.length + (items.length === 1 ? " file selected" : " files selected");
  summaryText.textContent = items.some((item) => item.path.includes("/"))
    ? "Folder structure will be preserved"
    : "Ready to add to the secure vault";
}

fileInput.addEventListener("change", () => {
  droppedUploadItems = [];
  updateSelection();
});
folderInput.addEventListener("change", () => {
  droppedUploadItems = [];
  updateSelection();
});

function readDirectoryEntries(reader) {
  return new Promise((resolve, reject) => {
    const entries = [];
    function readBatch() {
      reader.readEntries((batch) => {
        if (!batch.length) {
          resolve(entries);
          return;
        }
        entries.push(...batch);
        readBatch();
      }, reject);
    }
    readBatch();
  });
}

async function walkDroppedEntry(entry, parentPath = "") {
  if (entry.isFile) {
    return new Promise((resolve, reject) => {
      entry.file(
        (file) => resolve([{ file, path: parentPath + file.name }]),
        reject
      );
    });
  }

  if (entry.isDirectory) {
    const children = await readDirectoryEntries(entry.createReader());
    const files = [];
    const directoryPath = parentPath + entry.name + "/";
    for (const child of children) {
      files.push(...await walkDroppedEntry(child, directoryPath));
    }
    return files;
  }

  return [];
}

["dragenter", "dragover"].forEach((eventName) => {
  dropZone.addEventListener(eventName, (event) => {
    event.preventDefault();
    dropZone.classList.add("dragging");
  });
});
["dragleave", "drop"].forEach((eventName) => {
  dropZone.addEventListener(eventName, () => dropZone.classList.remove("dragging"));
});

dropZone.addEventListener("drop", async (event) => {
  event.preventDefault();
  summary.hidden = false;
  summaryTitle.textContent = "Reading dropped folder";
  summaryText.textContent = "Collecting the files inside it...";

  try {
    const entries = [...event.dataTransfer.items]
      .map((item) => item.webkitGetAsEntry ? item.webkitGetAsEntry() : null)
      .filter(Boolean);

    droppedUploadItems = [];
    if (entries.length) {
      for (const entry of entries) {
        droppedUploadItems.push(...await walkDroppedEntry(entry));
      }
    } else {
      droppedUploadItems = [...event.dataTransfer.files].map((file) => ({
        file,
        path: file.name
      }));
    }

    if (!droppedUploadItems.length) {
      throw new Error("The selected folder does not contain readable files");
    }
    fileInput.value = "";
    folderInput.value = "";
    updateSelection();
  } catch (error) {
    droppedUploadItems = [];
    summaryTitle.textContent = "Folder could not be read";
    summaryText.textContent = error.message || "Choose the folder using the Choose folder button";
  }
});

function readFileAsBase64(item) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const result = String(reader.result || "");
      const commaIndex = result.indexOf(",");
      resolve(commaIndex >= 0 ? result.slice(commaIndex + 1) : result);
    };
    reader.onerror = () => reject(new Error("Chrome could not read " + item.path));
    reader.readAsDataURL(item.file);
  });
}

async function uploadUsingCompatibleMode(items) {
  summaryTitle.textContent = "Preparing secure upload";
  summaryText.textContent = "Reading selected files";

  const encodedFiles = [];
  for (let index = 0; index < items.length; index += 1) {
    const item = items[index];
    summaryText.textContent = "Preparing file " + (index + 1) + " of " + items.length;
    encodedFiles.push({
      path: item.path,
      content: await readFileAsBase64(item)
    });
  }

  const response = await fetch("/vault/add-files-json", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ files: encodedFiles })
  });
  const result = await response.json();
  if (!response.ok || !result.ok) {
    throw new Error(result.error || "The upload could not be completed");
  }
  return result;
}

const uploadForm = document.querySelector(".upload-form");
uploadForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const selectedItems = selectedInputItems();

  if (!selectedItems.length) {
    summary.hidden = false;
    summaryTitle.textContent = "Choose a file first";
    summaryText.textContent = "Use Browse files, Choose folder, or drop a folder above";
    return;
  }

  const button = uploadForm.querySelector(".upload-submit");
  const originalButtonHtml = button.innerHTML;
  button.disabled = true;
  button.textContent = "Adding files...";
  summary.hidden = false;

  try {
    const result = await uploadUsingCompatibleMode(selectedItems);
    window.location.assign(result.redirect || "/");
  } catch (error) {
    summaryTitle.textContent = "Upload failed";
    summaryText.textContent = error.message || "The upload could not be completed";
    button.disabled = false;
    button.innerHTML = originalButtonHtml;
  }
});

const unlockForm = document.querySelector(".unlock-form");
const authOverlay = document.querySelector(".auth-overlay");
unlockForm.addEventListener("submit", () => {
  authOverlay.hidden = false;
});

document.querySelectorAll(".toast button").forEach((button) => {
  button.addEventListener("click", () => button.closest(".toast").remove());
});
window.setTimeout(() => {
  document.querySelectorAll(".toast").forEach((toast) => toast.remove());
}, 6500);
