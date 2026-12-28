// Written by the c4 plugin: the house look (reference/style.json of the plugin and "style" in house.json).
// Do not edit: the next run of a c4 script writes it again.
light {
    element "Element" {
        width 450
        height 300
        fontSize 24
        background #FFFFFF
        color #272822
        stroke #272822
        strokeWidth 3
        border Solid
    }
    element "Person" {
        shape Person
        background #EBC8BF
        stroke #FFFFFF
        strokeWidth 10
    }
    element "Software System" {
        shape RoundedBox
        background #C2DBF0
        stroke #355F7F
    }
    element "Container" {
        background #EFD3AE
        stroke #745424
    }
    element "Component" {
        background #BEE1CF
        stroke #3A6551
    }
    element "Boundary" {
        color #272822
        stroke #66665F
        strokeWidth 2
        border Solid
    }
    element "Boundary:SoftwareSystem" {
        shape RoundedBox
        background #F7FBFE
        stroke #355F7F
    }
    element "Boundary:Container" {
        shape Box
        background #FDFAF6
        stroke #745424
    }
    element "Deployment Node" {
        stroke #66665F
        strokeWidth 2
    }
    element "External" {
        background #E3E3DF
        stroke #66665F
    }
    element "Store" {
        shape Cylinder
    }
    element "Partial" {
        color #000000
        border Dashed
        opacity 70
    }
    element "Missing" {
        background #FFFFFF
        color #66665F
        border Dotted
    }
    relationship "Relationship" {
        color #272822
        thickness 2
        style Solid
        fontSize 20
        width 260
    }
    relationship "Missing" {
        color #66665F
        thickness 2
        style Dotted
    }
}
dark {
    element "Element" {
        width 450
        height 300
        fontSize 24
        background #272822
        color #F8F8F2
        stroke #F8F8F2
        strokeWidth 3
        border Solid
    }
    element "Person" {
        shape Person
        background #533832
        stroke #111111
        strokeWidth 10
    }
    element "Software System" {
        shape RoundedBox
        background #2A4356
        stroke #8AB7DB
    }
    element "Container" {
        background #4F3C21
        stroke #CFAA7A
    }
    element "Component" {
        background #2D463A
        stroke #8FBDA6
    }
    element "Boundary" {
        color #F8F8F2
        stroke #A1A19A
        strokeWidth 2
        border Solid
    }
    element "Boundary:SoftwareSystem" {
        shape RoundedBox
        background #252B30
        stroke #8AB7DB
    }
    element "Boundary:Container" {
        shape Box
        background #2E2924
        stroke #CFAA7A
    }
    element "Deployment Node" {
        stroke #A1A19A
        strokeWidth 2
    }
    element "External" {
        background #3B3C38
        stroke #A1A19A
    }
    element "Store" {
        shape Cylinder
    }
    element "Partial" {
        color #FFFFFF
        border Dashed
        opacity 70
    }
    element "Missing" {
        background #272822
        color #A1A19A
        border Dotted
    }
    relationship "Relationship" {
        color #F8F8F2
        thickness 2
        style Solid
        fontSize 20
        width 260
    }
    relationship "Missing" {
        color #A1A19A
        thickness 2
        style Dotted
    }
}
