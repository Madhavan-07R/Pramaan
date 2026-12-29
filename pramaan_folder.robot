*** Settings ***
Library    folder_lib.py

*** Test Cases ***
Process Invoice Folder
    ${results}=    Process Folder
    ${count}=    Get Length    ${results}
    Log To Console    \nProcessed ${count} invoice(s)
    FOR    ${r}    IN    @{results}
        Log To Console    ${r}[pdf] -> ${r}[status]
    END