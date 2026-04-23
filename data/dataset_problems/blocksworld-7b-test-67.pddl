

(define (problem BW-rand-7)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7  - block)

(:init
(handempty)
(ontable b1)
(on b2 b6)
(ontable b3)
(on b4 b3)
(on b5 b7)
(ontable b6)
(ontable b7)
(clear b1)
(clear b2)
(clear b4)
(clear b5)
)

(:goal
(and
(on b2 b1)
(on b3 b7)
(on b4 b3)
(on b5 b6)
(on b6 b4)
(on b7 b2))
)
)


