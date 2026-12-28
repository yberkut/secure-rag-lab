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
        strokeWidth 5
        border Solid
    }
    element "Boundary" {
        color #272822
        stroke #66665F
        strokeWidth 2
        border Solid
    }
    element "Deployment Node" {
        stroke #66665F
        strokeWidth 2
    }
    element "Person" {
        shape Person
        background #272822
        color #FFFFFF
    }
    element "External" {
        background #E3E3DF
        stroke #E3E3DF
    }
    element "Store" {
        shape Cylinder
    }
    element "Main" {
        background #D6A96E
        color #272822
    }
    element "Partial" {
        stroke #272822
        border Dashed
    }
    element "Missing" {
        background #FFFFFF
        color #66665F
        stroke #66665F
        strokeWidth 3
        border Dotted
    }
    relationship "Relationship" {
        color #272822
        thickness 3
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
        strokeWidth 5
        border Solid
    }
    element "Boundary" {
        color #F8F8F2
        stroke #A1A19A
        strokeWidth 2
        border Solid
    }
    element "Deployment Node" {
        stroke #A1A19A
        strokeWidth 2
    }
    element "Person" {
        shape Person
        background #F8F8F2
        color #272822
    }
    element "External" {
        background #3B3C38
        stroke #3B3C38
    }
    element "Store" {
        shape Cylinder
    }
    element "Main" {
        background #D6A96E
        color #272822
    }
    element "Partial" {
        stroke #F8F8F2
        border Dashed
    }
    element "Missing" {
        background #272822
        color #A1A19A
        stroke #A1A19A
        strokeWidth 3
        border Dotted
    }
    relationship "Relationship" {
        color #F8F8F2
        thickness 3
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
